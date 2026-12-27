# Load Test Report

This report summarizes the Locust results saved in this folder. The tests sent requests to `http://localhost:8000` while the number of active users increased.

## Response times and results

Times are in milliseconds. **Median** is the middle response time. **P95** is the time within which 95% of requests finished, and **P99** is the time within which 99% finished. A larger P95 or P99 means some users waited much longer than the typical user.

| Screenshot label | Users shown in Locust | Requests | Failed | Mean | Median | P95 | P99 | Max | Current RPS |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 10 users | 10 | 149 | 0 (0%) | 46.86 | 21 | 270 | 280 | 281 | 8.1 |
| 20 users | 20 | 607 | 0 (0%) | 52.98 | 29 | 260 | 510 | 536 | 10.1 |
| 40 users | 40 | 1,204 | 0 (0%) | 171.37 | 31 | 1,100 | 2,800 | 5,338 | 26.4 |
| 50 users | 50 | 807 | 0 (0%) | 87.62 | 29 | 210 | 1,400 | 3,133 | 25.4 |
| 100 users | 100 | 499 | 0 (0%) | 1,617.95 | 440 | 7,600 | 12,000 | 14,248 | 27.1 |
| 250 users | 222 (still loading) | 3,467 | 128 (3.7%) | 5,639.47 | 33 | 2,100 | 132,000 | 132,505 | 54.6 |

RPS means requests per second. The 250-user screenshot shows a target/run label of 250, but Locust had reached 222 active users and was still loading when the screenshot was taken. Its numbers are an in-progress snapshot, not a completed 250-user result.

## What the results show

- At 10 and 20 users, the screenshots show no failed requests and low median response times (21–29 ms).
- At 40 and 50 users, the median stayed low, but some requests took longer. The 40-user screenshot has a P95 of 1.1 seconds and a maximum of 5.3 seconds.
- At 100 users, response times increased sharply: the median was 440 ms, P95 was 7.6 seconds, and the slowest request was about 14.2 seconds.
- In the 222-user snapshot, Locust showed 128 failures out of 3,467 requests (about 3.7%). The P99 was 132 seconds and the maximum was about 132.5 seconds. This indicates that the service struggled under this load, especially for the slowest requests.
- The response times do not increase evenly between every screenshot. These are separate snapshots, so compare the overall trend and the high-load results rather than treating each row as a perfectly controlled step.

## Charts

### Requests per second and failures

The green line is requests per second (RPS); the red line is failures per second. Throughput rises as users are added and reaches roughly 60–65 RPS at its high point. The failure line is mostly at zero, with a few late spikes.

![Locust chart: total requests per second and failures per second](chart1.png)

### Response times

The orange line is the 50th percentile (median) and the purple line is the 95th percentile. The median stays near the bottom of this chart's scale, while the P95 has large spikes near the end, reaching roughly 120–132 seconds. This matches the very slow tail shown in the high-load screenshot.

![Locust chart: 50th and 95th percentile response times](chart2.png)

### Number of users

The chart rises to about 400 active users, then steps down and ends near 220. The 250-user screenshot is one snapshot at 222 users; it does not show the chart's earlier peak.

![Locust chart: number of active users](chart3.png)

## Locust statistics screenshots

These are the original screenshots used for the table above.

### 10 users

![Locust statistics with 10 users](10user.png)

### 20 users

![Locust statistics with 20 users](20user.png)

### 40 users

![Locust statistics with 40 users](40user.png)

### 50 users

![Locust statistics with 50 users](50user.png)

### 100 users

![Locust statistics with 100 users](100user.png)

### 250-user run snapshot (222 active users)

![Locust statistics from the 250-user run while 222 users were active](250user.png)

## CSV note

The CSV exports in this folder were last saved on December 12, 2026. The screenshots were saved on December 27, 2026, and their numbers do not consistently match the older CSV data. For example, the 10-user screenshot shows 149 requests and a 21 ms median, while `test_10_users_stats.csv` shows 162 requests and a 110 ms median. The 20-user screenshot shows 607 requests, while `test_20_users_stats.csv` contains only 3 requests. Several other per-user stats CSVs contain zero requests.

Because of these differences, the main table uses the aggregate values visible in the newer screenshots. Treat the CSV exports as older or incomplete records, not as the source for the screenshot results.
