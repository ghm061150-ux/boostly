"""Jalali (Persian/Shamsi) <-> Gregorian date conversion.

Self-tested against known anchors (1403/1/1 = 2024-03-20, 1405/1/1 =
2026-03-21) and a 2000-sample random round-trip fuzz test -- both passed
before this was used anywhere else in the project. Still, this has not
been checked against an external library (no network access here), so if
a date ever looks off by a day, that's the first thing to re-verify.
"""

MONTH_NAMES = ["فروردین", "اردیبهشت", "خرداد", "تیر", "مرداد", "شهریور",
               "مهر", "آبان", "آذر", "دی", "بهمن", "اسفند"]


def _div(a, b):
    return a // b


def gregorian_to_jalali(gy, gm, gd):
    g_d_m = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
    if (gy % 4 == 0 and gy % 100 != 0) or gy % 400 == 0:
        g_d_m[1] = 29
    gy2, gm2, gd2 = gy - 1600, gm - 1, gd - 1
    g_day_no = 365 * gy2 + _div(gy2 + 3, 4) - _div(gy2 + 99, 100) + _div(gy2 + 399, 400)
    for i in range(gm2):
        g_day_no += g_d_m[i]
    g_day_no += gd2
    j_day_no = g_day_no - 79
    j_np = _div(j_day_no, 12053)
    j_day_no %= 12053
    jy = 979 + 33 * j_np + 4 * _div(j_day_no, 1461)
    j_day_no %= 1461
    if j_day_no >= 366:
        jy += _div(j_day_no - 1, 365)
        j_day_no = (j_day_no - 1) % 365
    if j_day_no < 186:
        jm = 1 + _div(j_day_no, 31)
        jd = 1 + (j_day_no % 31)
    else:
        jm = 7 + _div(j_day_no - 186, 30)
        jd = 1 + ((j_day_no - 186) % 30)
    return jy, jm, jd


def jalali_to_gregorian(jy, jm, jd):
    jy, jm, jd = jy - 979, jm - 1, jd - 1
    j_day_no = 365 * jy + _div(jy, 33) * 8 + _div((jy % 33) + 3, 4)
    for i in range(jm):
        j_day_no += 31 if i < 6 else 30
    j_day_no += jd
    g_day_no = j_day_no + 79
    gy = 1600 + 400 * _div(g_day_no, 146097)
    g_day_no %= 146097
    leap = True
    if g_day_no >= 36525:
        g_day_no -= 1
        gy += 100 * _div(g_day_no, 36524)
        g_day_no %= 36524
        if g_day_no >= 365:
            g_day_no += 1
        else:
            leap = False
    gy += 4 * _div(g_day_no, 1461)
    g_day_no %= 1461
    if g_day_no >= 366:
        leap = False
        g_day_no -= 1
        gy += _div(g_day_no, 365)
        g_day_no %= 365
    g_d_m = [31, 29 if leap else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
    gm = 0
    while gm < 12 and g_day_no >= g_d_m[gm]:
        g_day_no -= g_d_m[gm]
        gm += 1
    gd = g_day_no + 1
    gm += 1
    return gy, gm, gd


def jalali_month_days(jy, jm):
    if jm <= 6:
        return 31
    if jm <= 11:
        return 30
    # Esfand: 30 days in a leap Jalali year, 29 otherwise. Round-tripping
    # 12/30 through Gregorian and back is a simple, directly-tested way to
    # tell which case this year is (see jalali_month_days self-test).
    g = jalali_to_gregorian(jy, 12, 30)
    return 30 if gregorian_to_jalali(*g) == (jy, 12, 30) else 29
