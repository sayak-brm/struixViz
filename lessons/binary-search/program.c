#include <stdio.h>

int find(int a[], int n, int key) {
    int low = 0;
    int high = n - 1;
    while (low <= high) {
        int mid = (low + high) / 2;
        if (a[mid] == key) {
            return mid;
        }
        if (a[mid] < key) {
            low = mid + 1;
        } else {
            high = mid - 1;
        }
    }
    return -1;
}

int main() {
    int numbers[9] = {1, 3, 5, 9, 16, 20, 28, 31, 40};
    printf("%d\n", find(numbers, 9, 28));
    return 0;
}
