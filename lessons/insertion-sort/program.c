#include <stdio.h>

void sort(int a[], int n) {
    for (int i = 1; i < n; i++) {
        int value = a[i];
        int gap = i;
        while (gap > 0 && a[gap - 1] > value) {
            a[gap] = a[gap - 1];
            gap--;
        }
        a[gap] = value;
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
