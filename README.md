# TinyC Compiler

This repository now contains a small **end-to-end C subset compiler** implemented in Python.

## What it supports

- `int main() { ... }`
- Integer literals
- Variable declarations and assignments
- Arithmetic: `+ - * /`
- Comparisons: `== != < <= > >=`
- `if / else`
- `while`
- `return`
- `print(expr);`

## Run

```bash
python tinyc_compiler.py path/to/program.c
```

Use `--dump` to inspect bytecode:

```bash
python tinyc_compiler.py --dump examples/sample.c
```

## Example program

```c
int main() {
    int i = 0;
    int s = 0;
    while (i < 5) {
        s = s + i;
        i = i + 1;
    }
    print(s);
    return s;
}
```

Expected output:

```text
10
return=10
```

## Tests

```bash
python -m unittest discover -s tests -v
```
