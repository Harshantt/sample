#!/usr/bin/env python3
"""A tiny end-to-end C compiler for a practical C subset.

Pipeline: tokenize -> parse -> compile to bytecode -> run on VM.

Supported features:
- int main() { ... }
- integer literals
- variable declarations: int x = expr; / int x;
- assignment: x = expr;
- arithmetic: + - * / and unary minus
- comparisons: == != < <= > >=
- if/else, while, block statements
- return expr;
- print(expr);
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple
import argparse


@dataclass
class Token:
    kind: str
    value: str
    pos: int


KEYWORDS = {"int", "return", "if", "else", "while", "print", "main"}
MULTI_OPS = {"==", "!=", "<=", ">="}
SINGLE = set("+-*/(){};,=<>")


def tokenize(source: str) -> List[Token]:
    tokens: List[Token] = []
    i = 0
    while i < len(source):
        c = source[i]
        if c.isspace():
            i += 1
            continue
        if i + 1 < len(source) and source[i : i + 2] in MULTI_OPS:
            v = source[i : i + 2]
            tokens.append(Token(v, v, i))
            i += 2
            continue
        if c in SINGLE:
            tokens.append(Token(c, c, i))
            i += 1
            continue
        if c.isdigit():
            j = i
            while j < len(source) and source[j].isdigit():
                j += 1
            v = source[i:j]
            tokens.append(Token("NUM", v, i))
            i = j
            continue
        if c.isalpha() or c == "_":
            j = i
            while j < len(source) and (source[j].isalnum() or source[j] == "_"):
                j += 1
            v = source[i:j]
            kind = v if v in KEYWORDS else "ID"
            tokens.append(Token(kind, v, i))
            i = j
            continue
        raise SyntaxError(f"Unexpected character {c!r} at {i}")
    tokens.append(Token("EOF", "", len(source)))
    return tokens


# AST
@dataclass
class Program:
    body: "Block"


@dataclass
class Block:
    stmts: List[object]


@dataclass
class Decl:
    name: str
    init: Optional[object]


@dataclass
class Assign:
    name: str
    expr: object


@dataclass
class If:
    cond: object
    then_branch: object
    else_branch: Optional[object]


@dataclass
class While:
    cond: object
    body: object


@dataclass
class Return:
    expr: object


@dataclass
class Print:
    expr: object


@dataclass
class ExprStmt:
    expr: object


@dataclass
class BinOp:
    op: str
    left: object
    right: object


@dataclass
class Unary:
    op: str
    expr: object


@dataclass
class Num:
    value: int


@dataclass
class Var:
    name: str


class Parser:
    def __init__(self, tokens: List[Token]):
        self.tokens = tokens
        self.i = 0

    def cur(self) -> Token:
        return self.tokens[self.i]

    def eat(self, kind: str) -> Token:
        t = self.cur()
        if t.kind != kind:
            raise SyntaxError(f"Expected {kind} at {t.pos}, got {t.kind}")
        self.i += 1
        return t

    def match(self, *kinds: str) -> bool:
        if self.cur().kind in kinds:
            self.i += 1
            return True
        return False

    def parse(self) -> Program:
        self.eat("int")
        self.eat("main")
        self.eat("(")
        self.eat(")")
        body = self.parse_block()
        self.eat("EOF")
        return Program(body)

    def parse_block(self) -> Block:
        self.eat("{")
        stmts = []
        while self.cur().kind != "}":
            stmts.append(self.parse_stmt())
        self.eat("}")
        return Block(stmts)

    def parse_stmt(self):
        if self.cur().kind == "{":
            return self.parse_block()
        if self.match("int"):
            name = self.eat("ID").value
            init = None
            if self.match("="):
                init = self.parse_expr()
            self.eat(";")
            return Decl(name, init)
        if self.match("if"):
            self.eat("(")
            cond = self.parse_expr()
            self.eat(")")
            then_branch = self.parse_stmt()
            else_branch = self.parse_stmt() if self.match("else") else None
            return If(cond, then_branch, else_branch)
        if self.match("while"):
            self.eat("(")
            cond = self.parse_expr()
            self.eat(")")
            return While(cond, self.parse_stmt())
        if self.match("return"):
            expr = self.parse_expr()
            self.eat(";")
            return Return(expr)
        if self.match("print"):
            self.eat("(")
            expr = self.parse_expr()
            self.eat(")")
            self.eat(";")
            return Print(expr)

        # assignment or expression statement
        if self.cur().kind == "ID" and self.tokens[self.i + 1].kind == "=":
            name = self.eat("ID").value
            self.eat("=")
            expr = self.parse_expr()
            self.eat(";")
            return Assign(name, expr)

        expr = self.parse_expr()
        self.eat(";")
        return ExprStmt(expr)

    def parse_expr(self):
        return self.parse_eq()

    def parse_eq(self):
        node = self.parse_rel()
        while self.cur().kind in ("==", "!="):
            op = self.eat(self.cur().kind).kind
            node = BinOp(op, node, self.parse_rel())
        return node

    def parse_rel(self):
        node = self.parse_add()
        while self.cur().kind in ("<", "<=", ">", ">="):
            op = self.eat(self.cur().kind).kind
            node = BinOp(op, node, self.parse_add())
        return node

    def parse_add(self):
        node = self.parse_mul()
        while self.cur().kind in ("+", "-"):
            op = self.eat(self.cur().kind).kind
            node = BinOp(op, node, self.parse_mul())
        return node

    def parse_mul(self):
        node = self.parse_unary()
        while self.cur().kind in ("*", "/"):
            op = self.eat(self.cur().kind).kind
            node = BinOp(op, node, self.parse_unary())
        return node

    def parse_unary(self):
        if self.match("-"):
            return Unary("-", self.parse_unary())
        return self.parse_primary()

    def parse_primary(self):
        if self.match("("):
            node = self.parse_expr()
            self.eat(")")
            return node
        if self.cur().kind == "NUM":
            return Num(int(self.eat("NUM").value))
        if self.cur().kind == "ID":
            return Var(self.eat("ID").value)
        t = self.cur()
        raise SyntaxError(f"Unexpected token {t.kind} at {t.pos}")


Instruction = Tuple[str, Optional[int]]


class Compiler:
    def __init__(self):
        self.code: List[Instruction] = []
        self.vars: Dict[str, int] = {}
        self.next_slot = 0

    def emit(self, op: str, arg: Optional[int] = None) -> int:
        self.code.append((op, arg))
        return len(self.code) - 1

    def patch(self, index: int, value: int):
        op, _ = self.code[index]
        self.code[index] = (op, value)

    def slot(self, name: str) -> int:
        if name not in self.vars:
            raise NameError(f"Undefined variable {name}")
        return self.vars[name]

    def compile_program(self, node: Program) -> List[Instruction]:
        self.compile_stmt(node.body)
        # fallback implicit return 0
        self.emit("PUSH", 0)
        self.emit("RET")
        return self.code

    def compile_stmt(self, node):
        if isinstance(node, Block):
            for s in node.stmts:
                self.compile_stmt(s)
        elif isinstance(node, Decl):
            if node.name in self.vars:
                raise NameError(f"Duplicate variable declaration: {node.name}")
            slot = self.next_slot
            self.vars[node.name] = slot
            self.next_slot += 1
            if node.init is None:
                self.emit("PUSH", 0)
            else:
                self.compile_expr(node.init)
            self.emit("STORE", slot)
        elif isinstance(node, Assign):
            self.compile_expr(node.expr)
            self.emit("STORE", self.slot(node.name))
        elif isinstance(node, If):
            self.compile_expr(node.cond)
            jz = self.emit("JZ", -1)
            self.compile_stmt(node.then_branch)
            if node.else_branch is not None:
                jmp = self.emit("JMP", -1)
                self.patch(jz, len(self.code))
                self.compile_stmt(node.else_branch)
                self.patch(jmp, len(self.code))
            else:
                self.patch(jz, len(self.code))
        elif isinstance(node, While):
            start = len(self.code)
            self.compile_expr(node.cond)
            jz = self.emit("JZ", -1)
            self.compile_stmt(node.body)
            self.emit("JMP", start)
            self.patch(jz, len(self.code))
        elif isinstance(node, Return):
            self.compile_expr(node.expr)
            self.emit("RET")
        elif isinstance(node, Print):
            self.compile_expr(node.expr)
            self.emit("PRINT")
        elif isinstance(node, ExprStmt):
            self.compile_expr(node.expr)
            self.emit("POP")
        else:
            raise TypeError(f"Unknown statement {node!r}")

    def compile_expr(self, node):
        if isinstance(node, Num):
            self.emit("PUSH", node.value)
        elif isinstance(node, Var):
            self.emit("LOAD", self.slot(node.name))
        elif isinstance(node, Unary):
            self.compile_expr(node.expr)
            if node.op == "-":
                self.emit("NEG")
            else:
                raise TypeError(f"Unknown unary op {node.op}")
        elif isinstance(node, BinOp):
            self.compile_expr(node.left)
            self.compile_expr(node.right)
            mapping = {
                "+": "ADD",
                "-": "SUB",
                "*": "MUL",
                "/": "DIV",
                "==": "EQ",
                "!=": "NE",
                "<": "LT",
                "<=": "LE",
                ">": "GT",
                ">=": "GE",
            }
            self.emit(mapping[node.op])
        else:
            raise TypeError(f"Unknown expression {node!r}")


class VM:
    def __init__(self, code: List[Instruction], nvars: int):
        self.code = code
        self.locals = [0] * nvars
        self.stack: List[int] = []
        self.pc = 0
        self.output: List[int] = []

    def pop(self) -> int:
        if not self.stack:
            raise RuntimeError("Stack underflow")
        return self.stack.pop()

    def run(self) -> int:
        while self.pc < len(self.code):
            op, arg = self.code[self.pc]
            self.pc += 1
            if op == "PUSH":
                self.stack.append(int(arg))
            elif op == "POP":
                self.pop()
            elif op == "LOAD":
                self.stack.append(self.locals[int(arg)])
            elif op == "STORE":
                self.locals[int(arg)] = self.pop()
            elif op == "NEG":
                self.stack.append(-self.pop())
            elif op == "ADD":
                b, a = self.pop(), self.pop()
                self.stack.append(a + b)
            elif op == "SUB":
                b, a = self.pop(), self.pop()
                self.stack.append(a - b)
            elif op == "MUL":
                b, a = self.pop(), self.pop()
                self.stack.append(a * b)
            elif op == "DIV":
                b, a = self.pop(), self.pop()
                self.stack.append(a // b)
            elif op == "EQ":
                b, a = self.pop(), self.pop()
                self.stack.append(1 if a == b else 0)
            elif op == "NE":
                b, a = self.pop(), self.pop()
                self.stack.append(1 if a != b else 0)
            elif op == "LT":
                b, a = self.pop(), self.pop()
                self.stack.append(1 if a < b else 0)
            elif op == "LE":
                b, a = self.pop(), self.pop()
                self.stack.append(1 if a <= b else 0)
            elif op == "GT":
                b, a = self.pop(), self.pop()
                self.stack.append(1 if a > b else 0)
            elif op == "GE":
                b, a = self.pop(), self.pop()
                self.stack.append(1 if a >= b else 0)
            elif op == "JZ":
                if self.pop() == 0:
                    self.pc = int(arg)
            elif op == "JMP":
                self.pc = int(arg)
            elif op == "PRINT":
                self.output.append(self.pop())
            elif op == "RET":
                return self.pop()
            else:
                raise RuntimeError(f"Unknown opcode {op}")
        raise RuntimeError("Program terminated without RET")


def compile_source(source: str) -> Tuple[List[Instruction], int]:
    tokens = tokenize(source)
    tree = Parser(tokens).parse()
    comp = Compiler()
    code = comp.compile_program(tree)
    return code, comp.next_slot


def run_source(source: str) -> Tuple[int, List[int], List[Instruction]]:
    code, nvars = compile_source(source)
    vm = VM(code, nvars)
    result = vm.run()
    return result, vm.output, code


def main() -> None:
    ap = argparse.ArgumentParser(description="Compile and execute TinyC source")
    ap.add_argument("file", help="Path to .c source")
    ap.add_argument("--dump", action="store_true", help="Dump generated bytecode")
    args = ap.parse_args()

    with open(args.file, "r", encoding="utf-8") as f:
        src = f.read()

    result, out, code = run_source(src)

    if args.dump:
        for i, instr in enumerate(code):
            print(f"{i:04d}: {instr}")

    for v in out:
        print(v)
    print(f"return={result}")


if __name__ == "__main__":
    main()
