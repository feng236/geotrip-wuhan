"""成员 C 个人报告专属实验：Locust 高并发接口压测脚本.

运行命令：
    locust -f experiments/exp_c_locustfile.py --host=http://localhost:8000
"""

from locust import HttpUser, between, task


class GeoTripUser(HttpUser):
    wait_time = between(0.5, 1.5)

    @task(3)
    def check_health(self) -> None:
        self.client.get("/api/health")

    @task(2)
    def optimize_wuhan_trip(self) -> None:
        self.client.post(
            "/api/spatial/optimize-trip",
            json={
                "daysCount": 3,
                "transportMode": "transit",
                "avoidCrossRiver": True,
                "pois": [
                    {"name": "黄鹤楼公园", "lng": 114.302556, "lat": 30.544639},
                    {"name": "湖北省博物馆", "lng": 114.365310, "lat": 30.561220},
                    {"name": "古德寺", "lng": 114.294312, "lat": 30.618450},
                    {"name": "汉口江滩公园", "lng": 114.307110, "lat": 30.588210},
                    {"name": "晴川阁", "lng": 114.279800, "lat": 30.557200},
                ],
            },
        )
