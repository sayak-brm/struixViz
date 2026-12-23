#include <stdio.h>

int split(int a[], int low, int high) {
    int pivot = a[high];
    int border = low;
    for (int i = low; i < high; i++) {
        if (a[i] < pivot) {
            int old = a[i];
            a[i] = a[border];
            a[border] = old;
            border++;
        }
    }
    a[high] = a[border];
    a[border] = pivot;
    return border;
}

void sort(int a[], int low, int high) {
    #pragma viz range a low high
    if (low < high) {
        int middle = split(a, low, high);
        sort(a, low, middle - 1);
        sort(a, middle + 1, high);
    }
}

int main() {
    int numbers[6] = {6, 3, 5, 1, 2, 4};
    sort(numbers, 0, 5);
    for (int i = 0; i < 6; i++) {
        printf("%d\n", numbers[i]);
    }
    return 0;
}
