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

void print(struct Tree *tree) {
    if (tree == NULL) {
        return;
    }
    printf("%d\n", tree->key);
    print(tree->left);
    print(tree->right);
}

int main() {
    int keys[5] = {40, 20, 50, 10, 30};
    struct Tree *root = NULL;
    for (int i = 0; i < 5; i++) {
        root = insert(root, keys[i]);
    }
    print(root);
    return 0;
}
