#include <stdio.h>

int items[4];
int front = 0;
int rear = 0;
int count = 0;

void put(int value) {
    if (count == 4) {
        printf("full\n");
        return;
    }
    items[rear] = value;
    rear = (rear + 1) % 4;
    count++;
}

int take() {
    int value = items[front];
    front = (front + 1) % 4;
    count--;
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
    while (count > 0) {
        printf("%d\n", take());
    }
    return 0;
}
