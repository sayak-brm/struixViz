#define main lesson_main
#include "program.c"
#undef main

int main() {
    fib(SIZE);
    return 0;
}
