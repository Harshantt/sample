int add(int a, int b) {
    return a + b;
}

int main() {
    int x = 5;
    int y = 7;
    int z = add(x, y);
    if (z == 12) {
        return 0;
    }
    return 1;
}
