# Tiny C Compiler

This repository contains a **complete end-to-end toy C compiler** implemented in Python.

## What it does

`mini_c_compiler.py` provides the full pipeline:

1. **Lexing** (tokenization)
2. **Parsing** into an AST
3. **Code generation** to x86-64 assembly
4. **Linking** with system `gcc` to produce a runnable executable

## Supported C subset

- `int` functions
- Function parameters (up to 6)
- Local `int` variables with declaration/initialization
- Arithmetic: `+ - * /`
- Comparisons: `== != < <= > >=`
- Assignment
- Statements:
  - expression statement
  - `return`
  - `if / else`
  - `while`
  - `for`
  - block `{ ... }`
- Function calls (up to 6 args)

## Usage

Compile to an executable:

```bash
python3 mini_c_compiler.py examples/fib.c -o fib
./fib
echo $?
```

Emit assembly only:

```bash
python3 mini_c_compiler.py examples/fib.c -S -o fib.s
```

## Example program

See `examples/fib.c`.

## Notes

This is intentionally a compact educational compiler, not a full ISO C implementation.
