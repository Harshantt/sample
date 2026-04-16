#!/usr/bin/env python3
"""A tiny end-to-end C compiler for a practical C subset.

Pipeline:
  C source -> tokens -> AST -> x86-64 assembly -> executable (via system gcc)
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional


KEYWORDS = {"int", "return", "if", "else", "while", "for"}
ARG_REGS = ["rdi", "rsi", "rdx", "rcx", "r8", "r9"]


@dataclass
class Token:
    kind: str
    value: str
    pos: int


class Lexer:
    def __init__(self, src: str):
        self.src = src
        self.i = 0

    def tokenize(self) -> List[Token]:
        tokens: List[Token] = []
        src = self.src
        while self.i < len(src):
            c = src[self.i]
            if c.isspace():
                self.i += 1
                continue
            if c == "/" and self._peek(1) == "/":
                self.i += 2
                while self.i < len(src) and src[self.i] != "\n":
                    self.i += 1
                continue
            if c == "/" and self._peek(1) == "*":
                self.i += 2
                while self.i + 1 < len(src) and not (src[self.i] == "*" and src[self.i + 1] == "/"):
                    self.i += 1
                if self.i + 1 >= len(src):
                    raise SyntaxError("Unterminated block comment")
                self.i += 2
                continue

            if c.isalpha() or c == "_":
                start = self.i
                self.i += 1
                while self.i < len(src) and (src[self.i].isalnum() or src[self.i] == "_"):
                    self.i += 1
                text = src[start:self.i]
                kind = "kw" if text in KEYWORDS else "ident"
                tokens.append(Token(kind, text, start))
                continue

            if c.isdigit():
                start = self.i
                self.i += 1
                while self.i < len(src) and src[self.i].isdigit():
                    self.i += 1
                tokens.append(Token("num", src[start:self.i], start))
                continue

            two = src[self.i:self.i + 2]
            if two in {"==", "!=", "<=", ">="}:
                tokens.append(Token("sym", two, self.i))
                self.i += 2
                continue

            if c in "+-*/(){};,<>=":
                tokens.append(Token("sym", c, self.i))
                self.i += 1
                continue

            raise SyntaxError(f"Unexpected character '{c}' at {self.i}")

        tokens.append(Token("eof", "", len(src)))
        return tokens

    def _peek(self, offset: int) -> str:
        idx = self.i + offset
        if idx >= len(self.src):
            return ""
        return self.src[idx]


@dataclass
class Expr:
    kind: str
    value: Optional[str] = None
    left: Optional["Expr"] = None
    right: Optional["Expr"] = None
    args: List["Expr"] = field(default_factory=list)


@dataclass
class Stmt:
    kind: str
    expr: Optional[Expr] = None
    body: List["Stmt"] = field(default_factory=list)
    then_stmt: Optional["Stmt"] = None
    else_stmt: Optional["Stmt"] = None
    init_stmt: Optional["Stmt"] = None
    cond_expr: Optional[Expr] = None
    post_expr: Optional[Expr] = None
    name: Optional[str] = None


@dataclass
class Function:
    name: str
    params: List[str]
    body: Stmt


@dataclass
class Program:
    functions: List[Function]


class Parser:
    def __init__(self, tokens: List[Token]):
        self.tokens = tokens
        self.i = 0

    def parse(self) -> Program:
        funcs = []
        while not self._at("eof"):
            funcs.append(self.parse_function())
        return Program(funcs)

    def parse_function(self) -> Function:
        self._expect_kw("int")
        name = self._expect("ident").value
        self._expect_sym("(")
        params: List[str] = []
        if not self._match_sym(")"):
            while True:
                self._expect_kw("int")
                params.append(self._expect("ident").value)
                if self._match_sym(")"):
                    break
                self._expect_sym(",")
        body = self.parse_block_stmt()
        return Function(name, params, body)

    def parse_block_stmt(self) -> Stmt:
        self._expect_sym("{")
        stmts = []
        while not self._match_sym("}"):
            stmts.append(self.parse_stmt())
        return Stmt(kind="block", body=stmts)

    def parse_stmt(self) -> Stmt:
        if self._match_kw("return"):
            expr = self.parse_expr()
            self._expect_sym(";")
            return Stmt(kind="return", expr=expr)

        if self._match_kw("if"):
            self._expect_sym("(")
            cond = self.parse_expr()
            self._expect_sym(")")
            then_stmt = self.parse_stmt()
            else_stmt = self.parse_stmt() if self._match_kw("else") else None
            return Stmt(kind="if", cond_expr=cond, then_stmt=then_stmt, else_stmt=else_stmt)

        if self._match_kw("while"):
            self._expect_sym("(")
            cond = self.parse_expr()
            self._expect_sym(")")
            body = self.parse_stmt()
            return Stmt(kind="while", cond_expr=cond, then_stmt=body)

        if self._match_kw("for"):
            self._expect_sym("(")
            init_stmt = None
            if not self._at_sym(";"):
                init_expr = self.parse_expr()
                init_stmt = Stmt(kind="expr", expr=init_expr)
            self._expect_sym(";")

            cond = None
            if not self._at_sym(";"):
                cond = self.parse_expr()
            self._expect_sym(";")

            post = None
            if not self._at_sym(")"):
                post = self.parse_expr()
            self._expect_sym(")")
            body = self.parse_stmt()
            return Stmt(kind="for", init_stmt=init_stmt, cond_expr=cond, post_expr=post, then_stmt=body)

        if self._at_sym("{"):
            return self.parse_block_stmt()

        if self._match_kw("int"):
            name = self._expect("ident").value
            init = None
            if self._match_sym("="):
                init = self.parse_expr()
            self._expect_sym(";")
            return Stmt(kind="decl", name=name, expr=init)

        expr = self.parse_expr()
        self._expect_sym(";")
        return Stmt(kind="expr", expr=expr)

    def parse_expr(self) -> Expr:
        return self.parse_assign()

    def parse_assign(self) -> Expr:
        node = self.parse_equality()
        if self._match_sym("="):
            return Expr(kind="assign", left=node, right=self.parse_assign())
        return node

    def parse_equality(self) -> Expr:
        node = self.parse_relational()
        while True:
            if self._match_sym("=="):
                node = Expr(kind="eq", left=node, right=self.parse_relational())
            elif self._match_sym("!="):
                node = Expr(kind="ne", left=node, right=self.parse_relational())
            else:
                return node

    def parse_relational(self) -> Expr:
        node = self.parse_add()
        while True:
            if self._match_sym("<"):
                node = Expr(kind="lt", left=node, right=self.parse_add())
            elif self._match_sym("<="):
                node = Expr(kind="le", left=node, right=self.parse_add())
            elif self._match_sym(">"):
                node = Expr(kind="lt", left=self.parse_add(), right=node)
            elif self._match_sym(">="):
                node = Expr(kind="le", left=self.parse_add(), right=node)
            else:
                return node

    def parse_add(self) -> Expr:
        node = self.parse_mul()
        while True:
            if self._match_sym("+"):
                node = Expr(kind="add", left=node, right=self.parse_mul())
            elif self._match_sym("-"):
                node = Expr(kind="sub", left=node, right=self.parse_mul())
            else:
                return node

    def parse_mul(self) -> Expr:
        node = self.parse_unary()
        while True:
            if self._match_sym("*"):
                node = Expr(kind="mul", left=node, right=self.parse_unary())
            elif self._match_sym("/"):
                node = Expr(kind="div", left=node, right=self.parse_unary())
            else:
                return node

    def parse_unary(self) -> Expr:
        if self._match_sym("+"):
            return self.parse_unary()
        if self._match_sym("-"):
            return Expr(kind="sub", left=Expr(kind="num", value="0"), right=self.parse_unary())
        return self.parse_primary()

    def parse_primary(self) -> Expr:
        if self._match_sym("("):
            node = self.parse_expr()
            self._expect_sym(")")
            return node

        if self._at("ident") and self._peek().value and self._peek().kind == "sym" and self._peek().value == "(":
            name = self._expect("ident").value
            self._expect_sym("(")
            args = []
            if not self._match_sym(")"):
                while True:
                    args.append(self.parse_expr())
                    if self._match_sym(")"):
                        break
                    self._expect_sym(",")
            return Expr(kind="call", value=name, args=args)

        if self._at("ident"):
            return Expr(kind="var", value=self._expect("ident").value)

        if self._at("num"):
            return Expr(kind="num", value=self._expect("num").value)

        raise SyntaxError(f"Unexpected token {self._cur().value!r} at {self._cur().pos}")

    def _cur(self) -> Token:
        return self.tokens[self.i]

    def _peek(self) -> Token:
        if self.i + 1 >= len(self.tokens):
            return self.tokens[-1]
        return self.tokens[self.i + 1]

    def _advance(self) -> Token:
        t = self.tokens[self.i]
        self.i += 1
        return t

    def _at(self, kind: str) -> bool:
        return self._cur().kind == kind

    def _at_sym(self, sym: str) -> bool:
        t = self._cur()
        return t.kind == "sym" and t.value == sym

    def _match_sym(self, sym: str) -> bool:
        if self._at_sym(sym):
            self._advance()
            return True
        return False

    def _match_kw(self, kw: str) -> bool:
        t = self._cur()
        if t.kind == "kw" and t.value == kw:
            self._advance()
            return True
        return False

    def _expect(self, kind: str) -> Token:
        t = self._cur()
        if t.kind != kind:
            raise SyntaxError(f"Expected {kind}, got {t.kind} {t.value!r} at {t.pos}")
        return self._advance()

    def _expect_sym(self, sym: str) -> None:
        if not self._match_sym(sym):
            t = self._cur()
            raise SyntaxError(f"Expected '{sym}', got {t.value!r} at {t.pos}")

    def _expect_kw(self, kw: str) -> None:
        if not self._match_kw(kw):
            t = self._cur()
            raise SyntaxError(f"Expected keyword '{kw}', got {t.value!r} at {t.pos}")


class Codegen:
    def __init__(self):
        self.lines: List[str] = []
        self.label_id = 0
        self.var_offsets: Dict[str, int] = {}

    def emit(self, line: str) -> None:
        self.lines.append(line)

    def unique(self, prefix: str) -> str:
        self.label_id += 1
        return f".{prefix}.{self.label_id}"

    def compile(self, program: Program) -> str:
        self.emit(".intel_syntax noprefix")
        for fn in program.functions:
            self.compile_function(fn)
        self.emit(".section .note.GNU-stack,\"\",@progbits")
        return "\n".join(self.lines) + "\n"

    def compile_function(self, fn: Function) -> None:
        self.var_offsets = {}
        offset = 0

        def collect(stmt: Stmt) -> None:
            nonlocal offset
            if stmt.kind == "decl" and stmt.name not in self.var_offsets:
                offset += 8
                self.var_offsets[stmt.name] = offset
            for child in stmt.body:
                collect(child)
            if stmt.then_stmt:
                collect(stmt.then_stmt)
            if stmt.else_stmt:
                collect(stmt.else_stmt)

        for p in fn.params:
            offset += 8
            self.var_offsets[p] = offset
        collect(fn.body)
        stack_size = ((offset + 15) // 16) * 16

        end_label = self.unique(f"end_{fn.name}")

        self.emit(f".globl {fn.name}")
        self.emit(f"{fn.name}:")
        self.emit("  push rbp")
        self.emit("  mov rbp, rsp")
        self.emit(f"  sub rsp, {stack_size}")

        for i, p in enumerate(fn.params):
            if i >= len(ARG_REGS):
                raise ValueError("Functions with >6 params are not supported")
            self.emit(f"  mov QWORD PTR [rbp-{self.var_offsets[p]}], {ARG_REGS[i]}")

        self.gen_stmt(fn.body, end_label)

        self.emit(f"{end_label}:")
        self.emit("  mov rsp, rbp")
        self.emit("  pop rbp")
        self.emit("  ret")

    def gen_stmt(self, stmt: Stmt, end_label: str) -> None:
        if stmt.kind == "block":
            for s in stmt.body:
                self.gen_stmt(s, end_label)
        elif stmt.kind == "return":
            self.gen_expr(stmt.expr)
            self.emit(f"  jmp {end_label}")
        elif stmt.kind == "expr":
            self.gen_expr(stmt.expr)
        elif stmt.kind == "decl":
            if stmt.expr is not None:
                self.gen_expr(Expr(kind="assign", left=Expr(kind="var", value=stmt.name), right=stmt.expr))
        elif stmt.kind == "if":
            else_label = self.unique("else")
            done_label = self.unique("ifend")
            self.gen_expr(stmt.cond_expr)
            self.emit("  cmp rax, 0")
            self.emit(f"  je {else_label}")
            self.gen_stmt(stmt.then_stmt, end_label)
            self.emit(f"  jmp {done_label}")
            self.emit(f"{else_label}:")
            if stmt.else_stmt:
                self.gen_stmt(stmt.else_stmt, end_label)
            self.emit(f"{done_label}:")
        elif stmt.kind == "while":
            begin = self.unique("while_begin")
            done = self.unique("while_end")
            self.emit(f"{begin}:")
            self.gen_expr(stmt.cond_expr)
            self.emit("  cmp rax, 0")
            self.emit(f"  je {done}")
            self.gen_stmt(stmt.then_stmt, end_label)
            self.emit(f"  jmp {begin}")
            self.emit(f"{done}:")
        elif stmt.kind == "for":
            begin = self.unique("for_begin")
            done = self.unique("for_end")
            if stmt.init_stmt:
                self.gen_stmt(stmt.init_stmt, end_label)
            self.emit(f"{begin}:")
            if stmt.cond_expr:
                self.gen_expr(stmt.cond_expr)
                self.emit("  cmp rax, 0")
                self.emit(f"  je {done}")
            self.gen_stmt(stmt.then_stmt, end_label)
            if stmt.post_expr:
                self.gen_expr(stmt.post_expr)
            self.emit(f"  jmp {begin}")
            self.emit(f"{done}:")
        else:
            raise ValueError(f"Unknown stmt kind {stmt.kind}")

    def gen_lvalue(self, expr: Expr) -> None:
        if expr.kind != "var" or expr.value not in self.var_offsets:
            raise ValueError("Left hand side must be a declared variable")
        self.emit(f"  lea rax, [rbp-{self.var_offsets[expr.value]}]")

    def gen_expr(self, expr: Expr) -> None:
        kind = expr.kind
        if kind == "num":
            self.emit(f"  mov rax, {expr.value}")
            return
        if kind == "var":
            if expr.value not in self.var_offsets:
                raise ValueError(f"Undefined variable '{expr.value}'")
            self.emit(f"  mov rax, QWORD PTR [rbp-{self.var_offsets[expr.value]}]")
            return
        if kind == "assign":
            self.gen_lvalue(expr.left)
            self.emit("  push rax")
            self.gen_expr(expr.right)
            self.emit("  pop rdi")
            self.emit("  mov QWORD PTR [rdi], rax")
            return
        if kind == "call":
            if len(expr.args) > len(ARG_REGS):
                raise ValueError("Calls with >6 args are not supported")
            for arg in expr.args:
                self.gen_expr(arg)
                self.emit("  push rax")
            for i in range(len(expr.args) - 1, -1, -1):
                self.emit(f"  pop {ARG_REGS[i]}")
            self.emit("  mov rax, 0")
            self.emit(f"  call {expr.value}")
            return

        self.gen_expr(expr.left)
        self.emit("  push rax")
        self.gen_expr(expr.right)
        self.emit("  pop rdi")

        if kind == "add":
            self.emit("  add rax, rdi")
        elif kind == "sub":
            self.emit("  mov rcx, rax")
            self.emit("  mov rax, rdi")
            self.emit("  sub rax, rcx")
        elif kind == "mul":
            self.emit("  imul rax, rdi")
        elif kind == "div":
            self.emit("  mov rcx, rax")
            self.emit("  mov rax, rdi")
            self.emit("  cqo")
            self.emit("  idiv rcx")
        elif kind in {"eq", "ne", "lt", "le"}:
            self.emit("  cmp rdi, rax")
            if kind == "eq":
                self.emit("  sete al")
            elif kind == "ne":
                self.emit("  setne al")
            elif kind == "lt":
                self.emit("  setl al")
            else:
                self.emit("  setle al")
            self.emit("  movzx rax, al")
        else:
            raise ValueError(f"Unsupported expression: {kind}")


def compile_to_asm(source: str) -> str:
    tokens = Lexer(source).tokenize()
    program = Parser(tokens).parse()
    return Codegen().compile(program)


def run_cli() -> int:
    ap = argparse.ArgumentParser(description="Tiny end-to-end C compiler")
    ap.add_argument("input", type=Path, help="Input C source file")
    ap.add_argument("-S", "--emit-asm", action="store_true", help="Only emit assembly")
    ap.add_argument("-o", "--output", type=Path, default=Path("a.out"), help="Output file path")
    args = ap.parse_args()

    source = args.input.read_text(encoding="utf-8")
    asm = compile_to_asm(source)

    if args.emit_asm:
        args.output.write_text(asm, encoding="utf-8")
        return 0

    asm_path = args.output.with_suffix(".s")
    asm_path.write_text(asm, encoding="utf-8")
    subprocess.run(["gcc", str(asm_path), "-no-pie", "-o", str(args.output)], check=True)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(run_cli())
    except (SyntaxError, ValueError, subprocess.CalledProcessError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        raise SystemExit(1)
