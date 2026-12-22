int main() {
    int a[7] = {7, 3, 5, 1, 8, 2, 6};
    for (int i = 1; i < 7; i++) {
        int value = a[i];
        int j = i - 1;
        while (j >= 0 && a[j] > value) {
            a[j + 1] = a[j];
            j--;
        }
        a[j + 1] = value;
    }
    return a[0];
}
