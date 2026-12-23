#define main lesson_main
#include "program.c"
#undef main

int main() {
    int a[SIZE];
    for (int i = 0; i < SIZE; i++) {
        a[i] = (i * 7 + 3) % SIZE;
    }
    int spare[SIZE];
    sort(a, spare, 0, SIZE - 1);
    return 0;
}
