#include <stdio.h>
#include <stdlib.h>

struct Tree {
    int key;
    struct Tree *left;
    struct Tree *right;
};

struct Tree *insert(struct Tree *tree, int key) {
    if (tree == NULL) {
        tree = malloc(sizeof(struct Tree));
        tree->key = key;
        tree->left = NULL;
        tree->right = NULL;
    } else if (key < tree->key) {
        tree->left = insert(tree->left, key);
    } else {
        tree->right = insert(tree->right, key);
    }
    return tree;
}

int main() {
    int keys[6] = {10, 20, 30, 40, 50, 60};
    struct Tree *root = NULL;
    for (int i = 0; i < 6; i++) {
        root = insert(root, keys[i]);
    }
    return 0;
}
