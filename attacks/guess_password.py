# Only for our own app on 127.0.0.1: guess the manager's password
import http.cookiejar
import re
import urllib.error
import urllib.parse
import urllib.request

URL = "http://127.0.0.1:5000/login"
guesses = ["123456789012345", "passwordpassword", "qwertyuiopasdfg", "iloveyou-iloveyou",
           "restaurant-manager", "manager-manager", "admin-admin-admin", "welcome-to-restaurant"]

browser = urllib.request.build_opener(
    urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
page = browser.open(URL).read().decode()
token = re.search(r'name="csrf_token" value="([^"]+)"', page).group(1)

for guess in guesses:
    data = urllib.parse.urlencode(
        {"username": "manager", "password": guess, "csrf_token": token})
    try:
        browser.open(URL, data.encode())
        print(guess, "-> CRACKED")
        break
    except urllib.error.HTTPError as e:
        print(guess, "->", e.code)
        if e.code == 429:
            print("Blocked by the rate limit.")
            break
