#include <stdio.h>
#include <stdlib.h>

struct Node {
    int value;
    struct Node *next;
};

struct Node *front = NULL;
struct Node *rear = NULL;

void put(int value) {
    struct Node *node = malloc(sizeof(struct Node));
    node->value = value;
    node->next = NULL;
    if (rear == NULL) {
        front = node;
    } else {
        rear->next = node;
    }
    rear = node;
}

int take() {
    struct Node *first = front;
    int value = first->value;
    front = first->next;
    free(first);
    return value;
}

int main() {
    put(3);
    put(8);
    printf("%d\n", take());
    put(5);
    while (front != NULL) {
        printf("%d\n", take());
    }
    put(7);
    return 0;
}
