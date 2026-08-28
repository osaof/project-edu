from app.services.business_objects import BusinessObjectService


class FakeEduDataClient:
    async def list_orders(self, user_id: str):
        return {"list": [{"orderId": 7, "orderNo": "ORD000001"}]}

    async def get_order(self, user_id: str, order_id: int):
        return {
            "orderId": order_id,
            "orderNo": "ORD000001",
            "orderStatusCode": "paid",
            "payableAmount": 1999,
            "items": [
                {
                    "orderItemId": 9,
                    "cohortId": 11,
                    "itemName": "Python 就业班",
                    "orderItemStatusCode": "paid",
                    "payableAmount": 1999,
                }
            ],
        }

    async def list_cohorts(self, user_id: str):
        return {
            "list": [
                {
                    "cohortId": 11,
                    "cohortName": "Python 第一期",
                    "seriesName": "Python 开发",
                    "enrollStatusCode": "active",
                }
            ]
        }


async def test_order_options_include_hidden_business_identifiers() -> None:
    service = BusinessObjectService(FakeEduDataClient())  # type: ignore[arg-type]
    options = await service.list_options("1001", "order")
    assert options[0].title == "Python 就业班"
    assert options[0].object.data["orderItemId"] == 9
    assert options[0].object.data["payableAmount"] == 1999


async def test_cohort_options_are_user_friendly() -> None:
    service = BusinessObjectService(FakeEduDataClient())  # type: ignore[arg-type]
    options = await service.list_options("1001", "cohort")
    assert options[0].title == "Python 第一期"
    assert options[0].description == "Python 开发"
