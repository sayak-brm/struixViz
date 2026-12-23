#include <stdio.h>

int items[4];
int front = 0;
int rear = 0;

void put(int value) {
    items[rear] = value;
    rear++;
}

int take() {
    int value = items[front];
    front++;
    return value;
}

int main() {
    put(3);
    put(8);
    put(5);
    printf("%d\n", take());
    printf("%d\n", take());
    put(6);
    put(7);
    while (front < rear) {
        printf("%d\n", take());
    }
    return 0;
}
