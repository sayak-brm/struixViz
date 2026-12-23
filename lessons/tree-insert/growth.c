#define main lesson_main
#include "program.c"
#undef main

int main() {
    struct Tree *root = NULL;
    for (int i = 0; i < SIZE; i++) {
        root = insert(root, (i * 7 + 3) % SIZE);
    }
    return 0;
}
