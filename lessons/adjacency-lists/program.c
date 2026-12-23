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

struct Node *neighbours[5];
int visited[5];

void connect(int a, int b) {
    neighbours[a] = push(neighbours[a], b);
    neighbours[b] = push(neighbours[b], a);
}

void visit(int node) {
    visited[node] = 1;
    printf("%d\n", node);
    for (struct Node *next = neighbours[node]; next != NULL; next = next->next) {
        if (!visited[next->value]) {
            visit(next->value);
        }
    }
}

int main() {
    connect(0, 1);
    connect(2, 0);
    connect(1, 3);
    connect(3, 4);
    visit(0);
    return 0;
}
