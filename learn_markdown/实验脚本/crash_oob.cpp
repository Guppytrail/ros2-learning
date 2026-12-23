// 故意崩溃：数组越界（栈破坏）
#include <cstdio>
#include <cstring>

void process_image(const char* data, int width, int height) {
    int* pixels = new int[width * height];
    for (int i = 0; i <= width * height; ++i) {    // ⭐ <= 越界一个
        pixels[i] = data[i % 16];
    }
    std::printf("first pixel = %d\n", pixels[0]);
    delete[] pixels;
}

int main() {
    char data[16] = {0};
    process_image(data, 64, 48);
    return 0;
}