#include <stdio.h>

int edges[6][6] = {
    {0, 1, 1, 0, 0, 0},
    {1, 0, 0, 1, 0, 0},
    {1, 0, 0, 1, 0, 0},
    {0, 1, 1, 0, 0, 0},
    {0, 0, 0, 0, 0, 1},
    {0, 0, 0, 0, 1, 0}
};
int visited[6];
#pragma viz graph edges visited

void search(int start) {
    int queue[6];
    int front = 0;
    int rear = 1;
    queue[0] = start;
    visited[start] = 1;
    while (front < rear) {
        int node = queue[front];
        front++;
        printf("%d\n", node);
        for (int next = 0; next < 6; next++) {
            if (edges[node][next] && !visited[next]) {
                visited[next] = 1;
                queue[rear] = next;
                rear++;
            }
        }
    }
}

int main() {
    search(0);
    return 0;
}
