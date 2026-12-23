#include <stdio.h>

void merge(int a[], int spare[], int low, int middle, int high) {
    int left = low;
    int right = middle + 1;
    for (int to = low; to <= high; to++) {
        if (right > high || (left <= middle && a[left] <= a[right])) {
            spare[to] = a[left];
            left++;
        } else {
            spare[to] = a[right];
            right++;
        }
    }
    for (int i = low; i <= high; i++) {
        a[i] = spare[i];
    }
}

void sort(int a[], int spare[], int low, int high) {
    #pragma viz range a low high
    if (low < high) {
        int middle = (low + high) / 2;
        sort(a, spare, low, middle);
        sort(a, spare, middle + 1, high);
        merge(a, spare, low, middle, high);
    }
}

int main() {
    int numbers[6] = {6, 3, 5, 1, 4, 2};
    int spare[6];
    sort(numbers, spare, 0, 5);
    for (int i = 0; i < 6; i++) {
        printf("%d\n", numbers[i]);
    }
    return 0;
}
