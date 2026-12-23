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

struct Node *table[4];

int slot(int key) {
    return key % 4;
}

void add(int key) {
    int i = slot(key);
    table[i] = push(table[i], key);
}

int has(int key) {
    struct Node *node = table[slot(key)];
    while (node != NULL && node->value != key) {
        node = node->next;
    }
    return node != NULL;
}

int main() {
    add(21);
    add(8);
    add(13);
    add(6);
    add(17);
    printf("%d\n", has(21));
    printf("%d\n", has(12));
    return 0;
}
