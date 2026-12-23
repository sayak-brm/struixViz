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

int main() {
    struct Node *list = NULL;
    list = push(list, 3);
    list = push(list, 8);
    list = push(list, 5);
    while (list != NULL) {
        struct Node *first = list;
        printf("%d\n", first->value);
        list = list->next;
        free(first);
    }
    return 0;
}
