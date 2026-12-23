// 故意崩溃：空指针解引用
#include <cstdio>
#include <string>

struct Config {
    int width;
    int height;
};

Config* load_config(bool fail) {
    if (fail) {
        return nullptr;          // ⭐ 模拟"配置加载失败"
    }
    static Config c{640, 480};
    return &c;
}

int compute_pixels(Config* cfg) {
    return cfg->width * cfg->height;    // ⭐ 空指针在这里崩
}

int main(int argc, char** argv) {
    bool fail = (argc > 1 && std::string(argv[1]) == "fail");
    Config* cfg = load_config(fail);
    int n = compute_pixels(cfg);
    std::printf("pixels = %d\n", n);
    return 0;
}