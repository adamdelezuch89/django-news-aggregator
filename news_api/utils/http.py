import requests
import socket
from urllib.parse import urlparse
from ipaddress import ip_address, AddressValueError
from django.conf import settings

# Zdefiniujmy limity w jednym miejscu
CONNECT_TIMEOUT = 5
READ_TIMEOUT = 15
MAX_REDIRECTS = 5
MAX_RESPONSE_SIZE_MB = 5
MAX_RESPONSE_SIZE_BYTES = MAX_RESPONSE_SIZE_MB * 1024 * 1024

class SSRFValidationException(Exception):
    """Wyjątek rzucany, gdy URL nie przejdzie walidacji SSRF."""
    pass

class ContentTooLargeException(Exception):
    """Wyjątek rzucany, gdy odpowiedź z serwera jest zbyt duża."""
    pass


def resolve_and_validate_ip(hostname: str):
    """
    Sprawdza, czy hostname rozwiązuje się na publiczny adres IP.
    Rzuca SSRFValidationException w przypadku błędu. Nie zwraca nic,
    służy tylko do walidacji.
    """
    try:
        ip_str = socket.gethostbyname(hostname)
        ip = ip_address(ip_str)
        if not ip.is_global:
            raise SSRFValidationException(f"Address '{hostname}' resolves to a non-global IP: {ip}")
    except socket.gaierror:
        raise SSRFValidationException(f"Could not resolve hostname: '{hostname}'")
    except AddressValueError:
        raise SSRFValidationException(f"Invalid IP address resolved for '{hostname}'")

def safe_rss_fetch(url: str, remaining_redirects: int = MAX_REDIRECTS) -> bytes:
    """
    Pobiera treść z podanego URL-a w bezpieczny sposób, chroniąc przed SSRF i DoS.
    """
    if remaining_redirects <= 0:
        raise requests.exceptions.TooManyRedirects("Exceeded maximum number of redirects.")

    try:
        parsed_url = urlparse(url)
        if parsed_url.scheme not in ('http', 'https'):
            raise SSRFValidationException(f"Invalid URL scheme: {parsed_url.scheme}")

        # KROK 1: Zwaliduj, czy domena wskazuje na publiczny adres IP.
        # To jest nasza główna ochrona przed SSRF. Robimy to tuż przed zapytaniem.
        resolve_and_validate_ip(parsed_url.hostname)

        headers = {'User-Agent': settings.RSS_DISCOVERY_USER_AGENT}
        
        # KROK 2: Wykonaj zapytanie na oryginalny URL (z nazwą domeny),
        # aby zapewnić poprawne działanie SNI dla HTTPS.
        with requests.get(
            url,
            stream=True,
            timeout=(CONNECT_TIMEOUT, READ_TIMEOUT),
            allow_redirects=False, # Obsługujemy przekierowania ręcznie dla walidacji
            headers=headers
        ) as response:
            
            if response.is_redirect:
                next_url = response.headers['Location']
                # Ważne: walidacja musi być wykonana ponownie dla nowej lokalizacji
                return safe_rss_fetch(next_url, remaining_redirects - 1)
            
            response.raise_for_status()

            content_length = response.headers.get('Content-Length')
            if content_length and int(content_length) > MAX_RESPONSE_SIZE_BYTES:
                raise ContentTooLargeException(
                    f"Content-Length ({content_length} bytes) exceeds the limit of {MAX_RESPONSE_SIZE_BYTES} bytes."
                )

            content = b''
            for chunk in response.iter_content(chunk_size=8192):
                content += chunk
                if len(content) > MAX_RESPONSE_SIZE_BYTES:
                    raise ContentTooLargeException(
                        f"Response size exceeds the limit of {MAX_RESPONSE_SIZE_BYTES} bytes."
                    )
            
            return content

    except requests.exceptions.RequestException as e:
        raise e