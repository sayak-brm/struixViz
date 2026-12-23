#include <stdio.h>

void sort(int a[], int n) {
    for (int start = 0; start < n - 1; start++) {
        int smallest = start;
        for (int i = start + 1; i < n; i++) {
            if (a[i] < a[smallest]) {
                smallest = i;
            }
        }
        int old = a[start];
        a[start] = a[smallest];
        a[smallest] = old;
    }
}

int main() {
    int numbers[5] = {4, 2, 5, 1, 3};
    sort(numbers, 5);
    for (int i = 0; i < 5; i++) {
        printf("%d\n", numbers[i]);
    }
    return 0;
}
