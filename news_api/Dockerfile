# --- Etap 1: Builder ---
# Używamy tego etapu do zainstalowania zależności deweloperskich i zbudowania pakietów.
FROM python:3.11-slim as builder

ENV PYTHONDONTWRITEBYTECODE 1
ENV PYTHONUNBUFFERED 1

WORKDIR /app

# Zainstaluj zależności systemowe potrzebne do budowania, np. dla psycopg2
RUN apt-get update && apt-get install -y libpq-dev gcc && rm -rf /var/lib/apt/lists/*

# Zainstaluj zależności Python do dedykowanego, przenośnego folderu
COPY requirements.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt


# --- Etap 2: Finalny Obraz ---
# Ten etap tworzy ostateczny, lekki i utwardzony obraz produkcyjny.
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE 1
ENV PYTHONUNBUFFERED 1

WORKDIR /app

# Zainstaluj tylko niezbędne zależności runtime'owe (libpq5 dla psycopg2)
# Nie instalujemy już gcc ani libpq-dev.
RUN apt-get update && apt-get install -y libpq5 && rm -rf /var/lib/apt/lists/*

# Stwórz dedykowanego użytkownika aplikacji bez uprawnień roota
RUN addgroup --system appuser && adduser --system --ingroup appuser appuser

# Skopiuj preinstalowane pakiety Pythona z etapu buildera
COPY --from=builder /install /usr/local

# Skopiuj kod aplikacji
COPY . .

# Zmień właściciela plików na użytkownika aplikacji
RUN chown -R appuser:appuser /app

# Przełącz na użytkownika non-root
USER appuser