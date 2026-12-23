#include <stdio.h>

int main() {
    int numbers[4] = {3, 8, 2, 5};
    int largest = numbers[0];
    for (int i = 1; i < 4; i++) {
        if (numbers[i] > largest) {
            largest = numbers[i];
        }
    }
    printf("%d\n", largest);
    return 0;
}
