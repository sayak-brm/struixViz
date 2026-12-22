int product[2][2];

int main() {
    int left[2][3] = {{1, 2, 3}, {4, 5, 6}};
    int right[3][2] = {{7, 8}, {9, 10}, {11, 12}};
    for (int row = 0; row < 2; row++) {
        for (int column = 0; column < 2; column++) {
            for (int k = 0; k < 3; k++) {
                product[row][column] += left[row][k] * right[k][column];
            }
        }
    }
    return product[1][1];
}
