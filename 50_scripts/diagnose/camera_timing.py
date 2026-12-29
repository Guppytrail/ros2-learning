#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""camera_timing.py —— D435i 数据质量与时间同步诊断（L1~L6）

六个判据，对应教材第 12 章《时间系统》：

  L1 单流帧间隔稳定性   帧间隔 std / 均值，阈值 < 1%
  L2 时钟域一致性       时间戳是否为 Unix epoch（global_time_enabled 生效）
  L3 时钟漂移           设备时间戳推进速率 vs CLOCK_MONOTONIC，阈值 < 100 ppm
  L4 传输延迟           接收时刻 − 帧时间戳 的中位数（固定延迟可标定补偿）
  L5 延迟抖动           offset 的 std，阈值 < 5 ms
  L6 跨流对齐           |stamp_color − stamp_depth|，阈值 < 1 帧周期（需 --with-depth）

用法：
  ./camera_timing.py                          # 默认 60 s，只测彩色
  ./camera_timing.py --duration 120 --with-depth
  ./camera_timing.py --with-depth --plot /tmp/cam.png

⭐ 设计要点（都是踩过的坑）：
  · 用 CLOCK_MONOTONIC 量间隔，用 REALTIME 算 offset —— 混用会算出天文数字
  · 采集期间必须持续 spin，不能用 sleep，否则 DDS 队列积压污染 offset
  · 图里必须同时画【标称线】和【实测均值线】，否则会把系统性偏差看成抖动
  · y 轴不能让 matplotlib 自动缩放，否则 ±1 ms 会被画成满屏波动
"""
import argparse
import bisect
import statistics
import sys
import time

import rclpy
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import Image

# ---- 判定阈值 ----
TH_JITTER_PCT   = 1.0     # L1 帧间隔 std/mean 上限（%）
TH_DRIFT_PPM    = 100.0   # L3 时钟漂移上限（ppm）
TH_OFFSET_STD   = 5.0     # L5 延迟抖动上限（ms）
TH_ALIGN_FRAMES = 1.0     # L6 跨流差上限（帧周期倍数）


class Collector(Node):
    """同时订阅彩色/深度，记录（帧时间戳, 墙钟, 单调钟）。"""

    def __init__(self, color_topic, depth_topic=None):
        super().__init__('camera_timing_probe')
        self.color = []          # (stamp, wall, mono)
        self.depth = []
        self.create_subscription(Image, color_topic,
                                 lambda m: self._rec(m, self.color),
                                 qos_profile_sensor_data)
        if depth_topic:
            self.create_subscription(Image, depth_topic,
                                     lambda m: self._rec(m, self.depth),
                                     qos_profile_sensor_data)

    def _rec(self, msg, store):
        stamp = msg.header.stamp.sec + msg.header.stamp.nanosec * 1e-9
        store.append((stamp, time.time(), time.monotonic()))


def collect(color_topic, depth_topic, duration):
    rclpy.init()
    node = Collector(color_topic, depth_topic)
    end = time.monotonic() + duration
    try:
        while time.monotonic() < end:
            rclpy.spin_once(node, timeout_sec=0.02)
    finally:
        rclpy.shutdown()
    return node.color, node.depth


def _fit(xs, ys):
    """最小二乘直线，返回 (斜率, 截距)。"""
    n = len(xs)
    mx = sum(xs) / n
    my = sum(ys) / n
    den = sum((x - mx) ** 2 for x in xs)
    if den == 0:
        return 0.0, my
    num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    k = num / den
    return k, my - k * mx


def analyse(color, depth, nominal_fps):
    """返回指标字典；数据不足返回 None。"""
    if len(color) < 20:
        return None

    # 去掉前 5%：启动瞬态（AE/AGC 收敛）
    i0 = max(1, int(len(color) * 0.05))
    cs = [r[0] for r in color[i0:]]
    cw = [r[1] for r in color[i0:]]
    cm = [r[2] for r in color[i0:]]

    nominal_dt = 1000.0 / nominal_fps          # ms
    dt = [(b - a) * 1000.0 for a, b in zip(cs, cs[1:])]
    t  = [m - cm[0] for m in cm]

    mean_dt = statistics.mean(dt)
    std_dt  = statistics.pstdev(dt)

    # L2 时钟域：时间戳是否 epoch
    now = time.time()
    epoch_ok = abs(cs[-1] - now) < 5.0

    # L3 漂移：设备时间戳 vs 单调钟（回归）
    slope, _ = _fit([m - cm[0] for m in cm], cs)
    drift_ppm = (slope - 1.0) * 1e6

    # L4/L5 接收延迟（墙钟 − 时间戳）
    off = [(w - s) * 1000.0 for s, w in zip(cs, cw)]
    off_med = statistics.median(off)
    off_std = statistics.pstdev(off)
    off_slope, off_icept = _fit(t, off)

    res = {
        'n_color': len(cs),
        'duration': t[-1],
        'nominal_dt': nominal_dt,
        'mean_dt': mean_dt,
        'std_dt': std_dt,
        'jitter_pct': std_dt / mean_dt * 100.0,
        'actual_fps': 1000.0 / mean_dt,
        'rate_ppm': (mean_dt / nominal_dt - 1.0) * 1e6,
        'epoch_ok': epoch_ok,
        'drift_ppm': drift_ppm,
        'off_med': off_med,
        'off_std': off_std,
        'off_slope_ms_s': off_slope,
        'off_slope_ppm': off_slope * 1000.0,
        'series': {'t': t, 'dt': dt, 'off': off, 'off_fit': (off_slope, off_icept),
                   'dt_t': t[1:]},
    }

    # L6 跨流对齐
    if len(depth) >= 20:
        ds = [r[0] for r in depth]
        deltas = []
        for s in cs:
            j = bisect.bisect_left(ds, s)
            cand = []
            if j < len(ds):
                cand.append(ds[j] - s)
            if j > 0:
                cand.append(ds[j - 1] - s)
            if cand:
                deltas.append(min(cand, key=abs) * 1e6)      # µs
        if deltas:
            res['n_depth'] = len(ds)
            res['n_pairs'] = len(deltas)
            res['align_max_us'] = max(abs(d) for d in deltas)
            res['align_zero'] = sum(1 for d in deltas if abs(d) < 1e-6)
            res['align_us'] = deltas
    return res


def report(r):
    """打印判据表。"""
    def ok(cond):
        return '\033[32mPASS\033[0m' if cond else '\033[31mFAIL\033[0m'

    print()
    print('=' * 68)
    print(' D435i 数据质量与时间同步诊断')
    print(' 彩色 %d 帧 / %.1f s   标称 %.3f fps' % (r['n_color'], r['duration'], 1000 / r['nominal_dt']))
    print('=' * 68)

    print('\n【L1】单流帧间隔稳定性')
    print('   均值 %.4f ms   标称 %.4f ms   偏差 %+.1f us (%+.0f ppm)'
          % (r['mean_dt'], r['nominal_dt'], (r['mean_dt'] - r['nominal_dt']) * 1000, r['rate_ppm']))
    print('   std  %.4f ms (%.3f%%)   实测帧率 %.4f Hz'
          % (r['std_dt'], r['jitter_pct'], r['actual_fps']))
    print('   抖动判据 < %.1f%%  →  %s' % (TH_JITTER_PCT, ok(r['jitter_pct'] < TH_JITTER_PCT)))

    print('\n【L2】时钟域一致性')
    print('   时间戳 %s  →  %s' % (
        time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(r['series']['t'][-1] + 0) if False else
                      time.localtime(time.time())),
        'Unix epoch 域' if r['epoch_ok'] else '设备独立时钟域'))
    print('   判据：与系统时间差 < 5 s  →  %s' % ok(r['epoch_ok']))

    print('\n【L3】时钟漂移（回归法，设备时间戳 vs CLOCK_MONOTONIC）')
    print('   %+.2f ppm   折算每小时 %+.4f s' % (r['drift_ppm'], r['drift_ppm'] * 3600 / 1e6))
    print('   判据 < %.0f ppm  →  %s' % (TH_DRIFT_PPM, ok(abs(r['drift_ppm']) < TH_DRIFT_PPM)))

    print('\n【L4】传输延迟（接收时刻 − 帧时间戳）')
    print('   中位 %.2f ms = %.3f 帧周期' % (r['off_med'], r['off_med'] / r['nominal_dt']))
    print('   说明：固定延迟可用常数标定补偿，不是缺陷')

    print('\n【L5】延迟抖动')
    print('   std %.3f ms (%.2f%% of median)   趋势 %+.4f ms/s (%+.1f ppm)'
          % (r['off_std'], r['off_std'] / r['off_med'] * 100,
             r['off_slope_ms_s'], r['off_slope_ppm']))
    print('   判据 < %.1f ms  →  %s' % (TH_OFFSET_STD, ok(r['off_std'] < TH_OFFSET_STD)))

    if 'n_pairs' in r:
        print('\n【L6】跨流对齐（color vs depth）')
        print('   %d / %d 帧时间戳完全相同   max|Δ| = %.3f us'
              % (r['align_zero'], r['n_pairs'], r['align_max_us']))
        print('   判据 < 1 帧周期 (%.0f ms)  →  %s'
              % (r['nominal_dt'], ok(r['align_max_us'] / 1000.0 < r['nominal_dt'] * TH_ALIGN_FRAMES)))
    else:
        print('\n【L6】跨流对齐 —— 未测（需要 --with-depth）')
    print()


def plot(r, path):
    """四联图。刻意固定量程并画双参考线，避免视觉误导。"""
    try:
        import matplotlib
        matplotlib.use('Agg')
        import matplotlib.pyplot as plt
    except ImportError:
        print('⚠️ 未安装 matplotlib，跳过出图')
        return False

    s = r['series']
    nom = r['nominal_dt']
    mean_dt = r['mean_dt']
    dev_us = [(d - nom) * 1000 for d in s['dt']]

    fig, ax = plt.subplots(2, 2, figsize=(13, 8))
    fig.suptitle(
        'D435i Data Quality   %.0f s / %d frames   nominal %.3f fps'
        % (r['duration'], r['n_color'], 1000 / nom),
        fontsize=12, fontweight='bold')

    # (1) 帧间隔时序 —— 同时画标称线和实测均值线
    a = ax[0, 0]
    a.plot(s['dt_t'], dev_us, lw=0.6, color='#2b6cb0', label='measured')
    a.axhline(0, color='crimson', ls='--', lw=1.1, label='nominal %.3f ms' % nom)
    a.axhline((mean_dt - nom) * 1000, color='#dd6b20', ls='-', lw=1.1,
              label='measured mean %+.1f us' % ((mean_dt - nom) * 1000))
    a.set_xlabel('time (s)')
    a.set_ylabel('deviation from nominal (us)')
    a.set_title('L1  interval deviation  mean %+.1f us (-%.0f ppm)  std %.1f us'
                % ((mean_dt - nom) * 1000, -r['rate_ppm'], r['std_dt'] * 1000), fontsize=9)
    a.legend(fontsize=7, loc='upper right')
    a.grid(alpha=0.3)

    # (2) 接收延迟 —— y 轴固定到 median ± 5σ，避免自动缩放夸大波动
    a = ax[0, 1]
    lo = r['off_med'] - 5 * r['off_std']
    hi = r['off_med'] + 5 * r['off_std']
    a.plot(s['t'], s['off'], lw=0.6, color='#2f855a', label='offset')
    k, b = s['off_fit']
    a.plot(s['t'], [k * x + b for x in s['t']], color='crimson', ls='--', lw=1.2,
           label='fit %+.4f ms/s (%+.1f ppm)' % (k, k * 1000))
    a.axhline(r['off_med'], color='#4a5568', ls=':', lw=1, label='median %.2f ms' % r['off_med'])
    a.set_ylim(lo, hi)
    a.set_xlabel('time (s)')
    a.set_ylabel('recv - stamp (ms)')
    a.set_title('L4/L5  latency median %.2f ms  std %.2f ms (%.1f%%)  [y = median +/-5 sigma]'
                % (r['off_med'], r['off_std'], r['off_std'] / r['off_med'] * 100), fontsize=9)
    a.legend(fontsize=7)
    a.grid(alpha=0.3)

    # (3) 偏差分布 —— 标出 0 和均值，区分「系统性偏差」与「抖动」
    a = ax[1, 0]
    a.hist(dev_us, bins=40, color='#805ad5', alpha=0.85, edgecolor='white', lw=0.3)
    a.axvline(0, color='crimson', ls='--', lw=1.2, label='nominal (0)')
    a.axvline((mean_dt - nom) * 1000, color='#dd6b20', ls='-', lw=1.2,
              label='mean %+.1f us' % ((mean_dt - nom) * 1000))
    a.set_xlabel('deviation from nominal (us)')
    a.set_ylabel('count')
    a.set_title('L1  distribution: systematic %+.1f us, jitter(std) %.1f us'
                % ((mean_dt - nom) * 1000, r['std_dt'] * 1000), fontsize=9)
    a.legend(fontsize=7)
    a.grid(alpha=0.3)

    # (4) 跨流对齐
    a = ax[1, 1]
    if 'align_us' in r:
        vals = r['align_us']
        uniq = sorted(set(round(v, 3) for v in vals))
        if len(uniq) <= 12:
            a.bar([str(u) for u in uniq], [sum(1 for v in vals if round(v, 3) == u) for u in uniq],
                  color='#dd6b20', alpha=0.9)
            a.set_xlabel('|stamp_color - stamp_depth| (us)')
            a.set_ylabel('frame pairs')
        else:
            a.hist(vals, bins=60, color='#dd6b20', alpha=0.9)
            a.set_xlabel('|stamp_color - stamp_depth| (us)')
            a.set_ylabel('frame pairs')
        a.set_title('L6  cross-stream: %d/%d pairs identical  max|d| = %.3f us'
                    % (r['align_zero'], r['n_pairs'], r['align_max_us']), fontsize=9)
    else:
        a.text(0.5, 0.5, 'not measured\n(run with --with-depth)',
               ha='center', va='center', transform=a.transAxes, fontsize=12, color='gray')
        a.set_title('L6  cross-stream alignment', fontsize=9)
    a.grid(alpha=0.3)

    plt.tight_layout(rect=[0, 0, 1, 0.955])
    plt.savefig(path, dpi=110)
    print('图已保存: %s' % path)
    return True



def plot_split(r, outdir):
    """给教材用的分图：每张只讲一件事，自带量纲与参考线。"""
    try:
        import matplotlib
        matplotlib.use('Agg')
        import matplotlib.pyplot as plt
    except ImportError:
        print('⚠️ 未安装 matplotlib，跳过分图')
        return False

    outdir = pathlib.Path(outdir) if (pathlib := __import__('pathlib')).Path else None
    outdir.mkdir(parents=True, exist_ok=True)

    s = r['series']
    nom = r['nominal_dt']
    mean_dt = r['mean_dt']
    dev_us = [(d - nom) * 1000 for d in s['dt']]
    sys_us = (mean_dt - nom) * 1000

    # 图 1：帧间隔 —— 时序 + 分布
    fig, ax = plt.subplots(1, 2, figsize=(12, 3.6))
    ax[0].plot(s['dt_t'], dev_us, lw=0.6, color='#2b6cb0', label='measured')
    ax[0].axhline(0, color='crimson', ls='--', lw=1.1, label='nominal %.3f ms' % nom)
    ax[0].axhline(sys_us, color='#dd6b20', ls='-', lw=1.1, label='mean %+.1f us' % sys_us)
    ax[0].set_xlabel('time (s)'); ax[0].set_ylabel('deviation (us)')
    ax[0].legend(fontsize=7); ax[0].grid(alpha=0.3)
    ax[0].set_title('(a) frame interval deviation', fontsize=10)

    ax[1].hist(dev_us, bins=40, color='#805ad5', alpha=0.85, edgecolor='white', lw=0.3)
    ax[1].axvline(0, color='crimson', ls='--', lw=1.2, label='nominal')
    ax[1].axvline(sys_us, color='#dd6b20', ls='-', lw=1.2, label='mean %+.1f us' % sys_us)
    ax[1].set_xlabel('deviation (us)'); ax[1].set_ylabel('count')
    ax[1].legend(fontsize=7); ax[1].grid(alpha=0.3)
    ax[1].set_title('(b) distribution: systematic %+.1f us, jitter %.1f us'
                    % (sys_us, r['std_dt'] * 1000), fontsize=10)
    fig.suptitle('Frame interval: stable (std %.1f us) but biased (%+.0f ppm)'
                 % (r['std_dt'] * 1000, r['rate_ppm']), fontsize=11, fontweight='bold')
    fig.tight_layout(rect=[0, 0, 1, 0.91])
    p1 = outdir / 'ch12_frame_interval.png'
    fig.savefig(p1, dpi=130); plt.close(fig)
    print('  %s' % p1)

    # 图 2：接收延迟 + 拟合
    fig, ax = plt.subplots(figsize=(9, 3.6))
    lo = r['off_med'] - 5 * r['off_std']
    hi = r['off_med'] + 5 * r['off_std']
    ax.plot(s['t'], s['off'], lw=0.6, color='#2f855a', label='recv - stamp')
    k, b = s['off_fit']
    ax.plot(s['t'], [k * x + b for x in s['t']], color='crimson', ls='--', lw=1.3,
            label='fit %+.4f ms/s (%+.1f ppm)' % (k, k * 1000))
    ax.axhline(r['off_med'], color='#4a5568', ls=':', lw=1,
               label='median %.2f ms = %.3f frames' % (r['off_med'], r['off_med'] / nom))
    ax.set_ylim(lo, hi)
    ax.set_xlabel('time (s)'); ax.set_ylabel('recv - stamp (ms)')
    ax.legend(fontsize=8); ax.grid(alpha=0.3)
    ax.set_title('Transfer latency: median %.2f ms, std %.2f ms (%.1f%%), y = median +/-5 sigma'
                 % (r['off_med'], r['off_std'], r['off_std'] / r['off_med'] * 100),
                 fontsize=10, fontweight='bold')
    fig.tight_layout()
    p2 = outdir / 'ch12_latency.png'
    fig.savefig(p2, dpi=130); plt.close(fig)
    print('  %s' % p2)

    # 图 3：跨流对齐
    if 'align_us' in r:
        fig, ax = plt.subplots(figsize=(7, 3.4))
        vals = r['align_us']
        uniq = sorted(set(round(v, 3) for v in vals))
        if len(uniq) <= 12:
            ax.bar([str(u) for u in uniq],
                   [sum(1 for v in vals if round(v, 3) == u) for u in uniq],
                   color='#dd6b20', alpha=0.9)
            ax.set_xlabel('|stamp_color - stamp_depth| (us)')
        else:
            ax.hist(vals, bins=60, color='#dd6b20', alpha=0.9)
            ax.set_xlabel('|stamp_color - stamp_depth| (us)')
        ax.set_ylabel('frame pairs'); ax.grid(alpha=0.3)
        ax.set_title('RGB-D alignment: %d/%d pairs share identical stamp (max |d| = %.3f us)'
                     % (r['align_zero'], r['n_pairs'], r['align_max_us']),
                     fontsize=10, fontweight='bold')
        fig.tight_layout()
        p3 = outdir / 'ch12_cross_stream.png'
        fig.savefig(p3, dpi=130); plt.close(fig)
        print('  %s' % p3)
    return True


def main():
    ap = argparse.ArgumentParser(description='D435i 数据质量与时间同步诊断')
    ap.add_argument('--duration', type=float, default=60.0, help='采集秒数（默认 60）')
    ap.add_argument('--color-topic', default='/camera/camera/color/image_raw')
    ap.add_argument('--depth-topic', default='/camera/camera/depth/image_rect_raw')
    ap.add_argument('--with-depth', action='store_true', help='同时测深度与跨流对齐(L6)')
    ap.add_argument('--fps', type=float, default=15.0, help='标称帧率（与 realsense.yaml 一致）')
    ap.add_argument('--plot', default=None, help='输出 PNG 路径（四联总图）')
    ap.add_argument('--split-dir', default=None,
                    help='输出分图目录（教材用：帧间隔/延迟/跨流各一张）')
    args = ap.parse_args()

    print('采集中 %.0f s（请勿中断）...' % args.duration)
    color, depth = collect(args.color_topic,
                           args.depth_topic if args.with_depth else None,
                           args.duration)
    r = analyse(color, depth, args.fps)
    if r is None:
        print('❌ 采集数据不足（收到 %d 帧），检查话题与 ROS_DOMAIN_ID' % len(color))
        sys.exit(1)
    report(r)
    if args.plot:
        plot(r, args.plot)
    if args.split_dir:
        plot_split(r, args.split_dir)


if __name__ == '__main__':
    main()
