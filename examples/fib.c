int fib(int n) {
    if (n <= 1) {
        return n;
    }
    return fib(n - 1) + fib(n - 2);
}

int main() {
    int i;
    int sum = 0;
    for (i = 0; i < 8; i = i + 1) {
        sum = sum + fib(i);
    }
    return sum;
}
