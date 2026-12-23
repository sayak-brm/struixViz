#include <stdio.h>

int edges[6][6] = {
    {0, 1, 1, 0, 0, 0},
    {1, 0, 0, 1, 0, 0},
    {1, 0, 0, 1, 1, 0},
    {0, 1, 1, 0, 0, 0},
    {0, 0, 1, 0, 0, 1},
    {0, 0, 0, 0, 1, 0}
};
int visited[6];
#pragma viz graph edges visited

void visit(int node) {
    visited[node] = 1;
    printf("%d\n", node);
    for (int next = 0; next < 6; next++) {
        if (edges[node][next] && !visited[next]) {
            visit(next);
        }
    }
}

int main() {
    visit(0);
    return 0;
}
