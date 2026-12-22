#include <stdio.h>

int length(char text[]) {
    int count = 0;
    while (text[count] != 0) {
        count++;
    }
    return count;
}

int main() {
    char word[] = "struix";
    int left = 0;
    int right = length(word) - 1;
    while (left < right) {
        int old = word[left];
        word[left] = word[right];
        word[right] = old;
        left++;
        right--;
    }
    printf("%s\n", word);
    return 0;
}
