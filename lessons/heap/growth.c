#define main lesson_main
#include "program.c"
#undef main

int main() {
    int heap[SIZE];
    for (int size = 0; size < SIZE; size++) {
        heap[size] = (size * 7 + 3) % SIZE;
        rise(heap, size);
    }
    for (int size = SIZE - 1; size > 0; size--) {
        heap[0] = heap[size];
        sink(heap, size);
    }
    return 0;
}
