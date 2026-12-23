#include <stdio.h>

int length(char *text) {
    char *end = text;
    while (*end != 0) {
        end++;
    }
    return end - text;
}

int main() {
    char word[4] = {'t', 'r', 'e', 'e'};
    printf("%d\n", length(word));
    return 0;
}
