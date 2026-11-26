from rest_framework.throttling import UserRateThrottle

class SearchThrottle(UserRateThrottle):
    scope="clinic_search"
    rate="30/min"

class AskThrottle(UserRateThrottle):
    scope="clinic_ask"
    rate="10/min"
