#define main lesson_main
#include "program.c"
#undef main

int main() {
    for (int i = 0; i < SIZE; i++) {
        add(i);
    }
    for (int i = 0; i < SIZE; i++) {
        has(i);
    }
    return 0;
}
