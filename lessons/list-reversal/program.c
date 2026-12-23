#include <stdio.h>
#include <stdlib.h>

struct Node {
    int value;
    struct Node *next;
};

struct Node *push(struct Node *list, int value) {
    struct Node *node = malloc(sizeof(struct Node));
    node->value = value;
    node->next = list;
    return node;
}

struct Node *reverse(struct Node *list) {
    struct Node *done = NULL;
    while (list != NULL) {
        struct Node *rest = list->next;
        list->next = done;
        done = list;
        list = rest;
    }
    return done;
}

int main() {
    struct Node *numbers = NULL;
    for (int i = 4; i > 0; i--) {
        numbers = push(numbers, i);
    }
    numbers = reverse(numbers);
    for (struct Node *node = numbers; node != NULL; node = node->next) {
        printf("%d\n", node->value);
    }
    return 0;
}
