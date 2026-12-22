#include <stdio.h>

int factorial(int n) {
    return n * factorial(n - 1);
}

int main() {
    printf("%d\n", factorial(4));
    return 0;
}
