#include <stdio.h>

void sort(int a[], int n) {
    for (int pass = 0; pass < n - 1; pass++) {
        for (int j = 0; j < n - 1 - pass; j++) {
            if (a[j] > a[j + 1]) {
                int old = a[j];
                a[j] = a[j + 1];
                a[j + 1] = old;
            }
        }
    }
}

int main() {
    int numbers[5] = {5, 2, 4, 1, 3};
    sort(numbers, 5);
    for (int i = 0; i < 5; i++) {
        printf("%d\n", numbers[i]);
    }
    return 0;
}
