#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""calib_synthetic.py —— 合成棋盘格标定，验证标定流程并观察各参数可信度

对应第 15 章实验 15.3。

做法：
  1. 给定"真值"内参 K_true 与畸变 dist_true
  2. 生成 9x6 棋盘格的三维点，随机位姿投影成二维点
  3. 加 0.3 px 检测噪声
  4. 用 cv2.calibrateCamera 反解
  5. 比较反解值与真值

⭐ 为什么不直接对着真相机标定？
   合成数据有"真值"可比，能定量看出哪个参数标得准、哪个不准。
   这是理解标定局限性的最快方式。真实标定换 findChessboardCorners 即可。

依赖：python3-opencv（Ubuntu: sudo apt install python3-opencv）
"""
import cv2
import numpy as np

W, H = 424, 240
K_TRUE = np.array([[320.0, 0.0, 212.0],
                   [0.0, 320.0, 120.0],
                   [0.0, 0.0, 1.0]])
DIST_TRUE = np.array([-0.12, 0.06, 0.0005, -0.0005, 0.0])

PATTERN = (9, 6)        # 内角点
SQUARE = 0.025          # 方格边长，米
NOISE_PX = 0.3          # 角点检测噪声
TARGET_VIEWS = 15
SEED = 0


def build_object_points():
    objp = np.zeros((PATTERN[0] * PATTERN[1], 3), np.float32)
    objp[:, :2] = np.mgrid[0:PATTERN[0], 0:PATTERN[1]].T.reshape(-1, 2) * SQUARE
    return objp


def synthesize(objp):
    """随机位姿投影，返回 (objpoints, imgpoints)"""
    np.random.seed(SEED)
    objpoints, imgpoints = [], []
    guard = 0
    while len(objpoints) < TARGET_VIEWS and guard < 500:
        guard += 1
        rvec = np.random.uniform(-0.30, 0.30, 3)
        tvec = np.array([np.random.uniform(-0.05, 0.05),
                         np.random.uniform(-0.03, 0.03),
                         np.random.uniform(0.20, 0.36)])
        proj, _ = cv2.projectPoints(objp, rvec, tvec, K_TRUE, DIST_TRUE)
        proj = proj.reshape(-1, 2)
        inside = ((proj[:, 0] > 2) & (proj[:, 0] < W - 2) &
                  (proj[:, 1] > 2) & (proj[:, 1] < H - 2))
        if inside.sum() < len(objp) * 0.9:
            continue
        noisy = proj + np.random.normal(0, NOISE_PX, proj.shape)
        objpoints.append(objp)
        imgpoints.append(noisy.astype(np.float32))
    return objpoints, imgpoints


def main():
    objp = build_object_points()
    objpoints, imgpoints = synthesize(objp)
    print('合成位姿 %d 个，检测噪声 %.1f px' % (len(objpoints), NOISE_PX))

    rms, K_est, dist_est, _, _ = cv2.calibrateCamera(
        objpoints, imgpoints, (W, H), None, None)
    print('重投影 RMS 误差: %.4f px' % rms)
    print()
    print('%-8s %-14s %-14s %s' % ('参数', '真值', '反解值', '相对误差'))
    print('-' * 52)
    for name, t, e in [('fx', K_TRUE[0, 0], K_est[0, 0]),
                       ('fy', K_TRUE[1, 1], K_est[1, 1]),
                       ('cx', K_TRUE[0, 2], K_est[0, 2]),
                       ('cy', K_TRUE[1, 2], K_est[1, 2])]:
        print('%-8s %-14.4f %-14.4f %.3f%%' % (name, t, e, abs(e - t) / t * 100))
    de = dist_est.ravel()
    for i, name in enumerate(['k1', 'k2', 'p1', 'p2', 'k3']):
        t, e = DIST_TRUE[i], de[i]
        rel = ('%.2f%%' % (abs(e - t) / abs(t) * 100)) if abs(t) > 1e-6 else '-'
        print('%-8s %-14.5f %-14.5f %s' % (name, t, e, rel))
    print()
    print('结论：fx/fy 最可信（<1%），cx/cy 最差（1~3%），')
    print('      切向畸变 p1/p2 真值近零，噪声大于信号，标不出来。')


if __name__ == '__main__':
    main()
