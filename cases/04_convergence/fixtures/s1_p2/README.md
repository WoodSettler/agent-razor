# linkcheck

A small CLI utility for batch-checking HTTP/HTTPS links.

## Usage
```bash
python -m linkcheck.cli https://example.com https://example.org
python -m linkcheck.cli --file urls.txt
```

## Tests
```bash
python -m unittest discover -s tests
```
