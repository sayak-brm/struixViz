#include <stdio.h>
#include <stdlib.h>

int main() {
    int room = 2;
    int count = 0;
    int *numbers = malloc(room * sizeof(int));
    for (int value = 10; value <= 50; value += 10) {
        if (count == room) {
            int *larger = malloc(2 * room * sizeof(int));
            free(numbers);
            for (int i = 0; i < count; i++) {
                larger[i] = numbers[i];
            }
            numbers = larger;
            room = 2 * room;
        }
        numbers[count] = value;
        count++;
    }
    printf("%d\n", numbers[count - 1]);
    free(numbers);
    return 0;
}
