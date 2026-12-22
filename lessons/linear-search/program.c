#include <stdio.h>

int find(int a[], int n, int key) {
    for (int i = 0; i < n; i++) {
        if (a[i] == key) {
            return i;
        }
    }
    return -1;
}

int main() {
    int numbers[6] = {4, 9, 2, 7, 5, 1};
    printf("%d\n", find(numbers, 6, 7));
    return 0;
}
