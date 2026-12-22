#include <stdio.h>

void rise(int heap[], int child) {
    while (child > 0) {
        int parent = (child - 1) / 2;
        if (heap[parent] <= heap[child]) {
            break;
        }
        int old = heap[child];
        heap[child] = heap[parent];
        heap[parent] = old;
        child = parent;
    }
}

void sink(int heap[], int size) {
    int parent = 0;
    while (2 * parent + 1 < size) {
        int child = 2 * parent + 1;
        if (child + 1 < size && heap[child + 1] < heap[child]) {
            child++;
        }
        if (heap[parent] <= heap[child]) {
            break;
        }
        int old = heap[child];
        heap[child] = heap[parent];
        heap[parent] = old;
        parent = child;
    }
}

int main() {
    int values[5] = {5, 3, 8, 1, 4};
    int heap[5];
    int size = 0;
    #pragma viz tree heap size
    for (int i = 0; i < 5; i++) {
        heap[size] = values[i];
        size++;
        rise(heap, size - 1);
    }
    while (size > 0) {
        printf("%d\n", heap[0]);
        size--;
        heap[0] = heap[size];
        sink(heap, size);
    }
    return 0;
}
