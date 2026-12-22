#define main lesson_main
#include "program.c"
#undef main

int main() {
    factorial(SIZE);
    return 0;
}
