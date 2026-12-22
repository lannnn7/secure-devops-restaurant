# Restaurant table booking

A small Flask app. Customers book tables, the manager manages tables and bookings. All data is invented. Run it only on your own computer.

## How to run it (Windows, VS Code terminal)

1. Open this folder in VS Code and open a terminal.
2. Make the virtual environment and install the libraries:

       python -m venv venv
       venv\Scripts\activate
       pip install -r requirements.txt

3. Make two keys:

       python -c "import secrets; print(secrets.token_hex(32))"
       python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"

4. Make a new file named exactly `.env`, copy the two lines from `.env.example` into it, and paste your keys. The first key is SECRET_KEY, the second is PHONE_KEY.
5. Make the database, then start the app:

       python init_db.py
       python app.py

6. Open http://127.0.0.1:5000

On macOS or Linux, use `source venv/bin/activate` in step 2.

## Test accounts

| Username | Password | Role |
|---|---|---|
| sara | green-tiger-lake | customer |
| ali | yellow-piano-road | customer |
| manager | welcome-to-restaurant | manager |

## Run the tests

    pytest -q

You should see 19 passed. The tests use their own file, test.db.

## Show each attack with the defence off and on

The three switches are near the top of `app.py`. Change one to `False`, save, restart the app and run the attack. Change it back to `True`, restart and run it again. Run `python init_db.py` before each demo to get the starting data back.

| Concept | Switch | Attack |
|---|---|---|
| Role-based access control | RBAC_ON | Log in as sara and open http://127.0.0.1:5000/manager |
| CSRF protection | WTF_CSRF_ENABLED | Log in as sara. In a second terminal run `python -m http.server 8000 --directory attacks`. Open http://127.0.0.1:8000/evil.html in the same browser and click the button |
| Rate limiting on login | RATE_LIMIT_ON | In a second terminal run `python attacks/guess_password.py` |

Use 127.0.0.1 in the address bar, not localhost. The browser treats them as two different sites.
Contributor: Lana Ahmad Abdulla and Rewar Mohammed HamaKareem

## Run with Docker

    docker build -t myapp:v1 .
    docker run --rm -p 5000:5000 --env-file .env myapp:v1

## Run with Kubernetes

    kubectl create secret generic myapp-secrets --from-env-file=.env
    kubectl apply -f deployment.yaml
    kubectl apply -f service.yaml
    kubectl port-forward service/myapp 5000:5000