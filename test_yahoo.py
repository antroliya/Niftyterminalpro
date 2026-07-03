from yahoo import YahooAPI

api = YahooAPI()

market = api.last_price()

print()

print("Symbol          :", market["symbol"])
print("Price           :", market["price"])
print("Previous Close  :", market["previous_close"])
print("Currency        :", market["currency"])
print("Exchange        :", market["exchange"])

print()