import sqlite3
import sys

from scraper import settings
from scraper.scraper import Scraper

username = sys.argv[1]

params = settings.ParametersScraper()
conn = sqlite3.connect(params.DB_PATH)
try:
    Scraper(params=params, conn=conn).integrate_user(username, add_friends=False)
finally:
    conn.close()