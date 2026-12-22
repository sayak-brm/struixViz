int factorial(int n) {
    return n * factorial(n - 1);
}

int main() {
    PRINT(factorial(4));
    return 0;
}
