#include <stdio.h>

int items[4];
int top = 0;

void push(int value) {
    items[top] = value;
    top++;
}

int pop() {
    top--;
    return items[top];
}

int main() {
    push(3);
    push(8);
    push(5);
    printf("%d\n", pop());
    push(6);
    push(7);
    push(9);
    while (top > 0) {
        printf("%d\n", pop());
    }
    return 0;
}
