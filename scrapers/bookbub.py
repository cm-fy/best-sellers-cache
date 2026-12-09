# -*- coding: utf-8 -*-
"""BookBub daily ebook deals scraper for best-sellers-cache."""

import html
import json
import os
import re
import time
import urllib.request
from datetime import datetime, timezone

from .common import build_book_entry, generate_metadata, save_json

BOOKBUB_BASE = 'https://www.bookbub.com/deals_api/deals'

BOOKBUB_FEEDS = [
    ('all', 'BookBub: All Ebook Deals', BOOKBUB_BASE),
    ('free', 'BookBub: Free Ebooks', f'{BOOKBUB_BASE}?price=0'),
    ('bestsellers', 'BookBub: Bestsellers', f'{BOOKBUB_BASE}?category_names%5B%5D=bestsellers'),
    ('fiction', 'BookBub: Literary Fiction', f'{BOOKBUB_BASE}?category_names%5B%5D=literary-fiction'),
    ('crime', 'BookBub: Crime Fiction', f'{BOOKBUB_BASE}?category_names%5B%5D=crime-fiction'),
    ('thrillers', 'BookBub: Thrillers', f'{BOOKBUB_BASE}?category_names%5B%5D=thrillers'),
    ('scifi', 'BookBub: Science Fiction', f'{BOOKBUB_BASE}?category_names%5B%5D=science-fiction'),
    ('fantasy', 'BookBub: Fantasy', f'{BOOKBUB_BASE}?category_names%5B%5D=fantasy'),
    ('romance', 'BookBub: Contemporary Romance', f'{BOOKBUB_BASE}?category_names%5B%5D=contemporary-romance'),
    ('historical', 'BookBub: Historical Fiction', f'{BOOKBUB_BASE}?category_names%5B%5D=historical-fiction'),
    ('biographies', 'BookBub: Biographies & Memoirs', f'{BOOKBUB_BASE}?category_names%5B%5D=biographies-and-memoirs'),
    ('history', 'BookBub: History', f'{BOOKBUB_BASE}?category_names%5B%5D=history'),
    ('nonfiction', 'BookBub: General Nonfiction', f'{BOOKBUB_BASE}?category_names%5B%5D=general-nonfiction'),
    ('ya', 'BookBub: Teen & Young Adult', f'{BOOKBUB_BASE}?category_names%5B%5D=teen-and-young-adult'),
]

BOOKBUB_HEADERS = {
    'User-Agent': (
        'Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
        'AppleWebKit/537.36 (KHTML, like Gecko) '
        'Chrome/124.0.0.0 Safari/537.36'
    ),
    'Accept': 'application/json, */*;q=0.9',
    'Accept-Language': 'en-US,en;q=0.9',
    'Accept-Encoding': 'identity',
    'X-Requested-With': 'XMLHttpRequest',
    'Connection': 'keep-alive',
}


def _clean_blurb(raw_html):
    text = re.sub(r'<[^>]+>', ' ', raw_html or '')
    text = html.unescape(text)
    return re.sub(r'\s+', ' ', text).strip()


def _parse_feed(raw_json, category_label):
    data = json.loads(raw_json or '{}')
    books_raw = data.get('books') or []
    entries = []
    for idx, b in enumerate(books_raw, 1):
        title = (b.get('title') or '').strip()
        if not title:
            continue
        authors = (b.get('authors') or '').strip() or '—'
        cover_url = (b.get('coverUrl') or '').strip()
        book_url = (b.get('url') or '').strip()
        deal_price = (b.get('dealPrice') or '').strip()
        retail_price = (b.get('retailPrice') or '').strip()

        if deal_price and retail_price:
            price_tag = f'{deal_price} (was {retail_price})'
        elif deal_price:
            price_tag = deal_price
        else:
            price_tag = 'BookBub Deal'

        blurb = _clean_blurb(b.get('blurb') or '')
        avails = b.get('availabilities') or []
        retailers = [
            (a.get('retailerName') or '').strip()
            for a in avails
            if (a.get('retailerName') or '').strip()
        ]
        if retailers:
            blurb = (f'{blurb}\n\n' if blurb else '') + 'Available on: ' + ', '.join(retailers)

        buy_links = []
        if book_url:
            buy_links.append({'name': 'BookBub', 'url': book_url})

        entries.append(
            build_book_entry(
                rank=idx,
                title=title,
                author=authors,
                authors=authors,
                publisher=price_tag,
                cover_url=cover_url,
                source_url=book_url,
                description=blurb,
                category=category_label,
                buy_links=buy_links,
            )
        )
    return entries


def _fetch_bookbub_json(api_url, timeout=20, retries=2):
    for attempt in range(1, retries + 1):
        try:
            req = urllib.request.Request(api_url, headers=BOOKBUB_HEADERS)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read().decode('utf-8', errors='replace')
        except Exception:
            if attempt == retries:
                raise
            time.sleep(1.0 * attempt)
    return ''


def run_bookbub_scraper(output_dir):
    out_folder = os.path.join(output_dir, 'bookbub')
    os.makedirs(out_folder, exist_ok=True)
    now = datetime.now(timezone.utc).isoformat()
    items_by_category = {}

    for slug, label, api_url in BOOKBUB_FEEDS:
        dest_path = os.path.join(out_folder, f'{slug}.json')
        try:
            raw = _fetch_bookbub_json(api_url)
            books = _parse_feed(raw, label)
            if books:
                payload = {
                    'source': 'BookBub Deals',
                    'slug': slug,
                    'category': label,
                    'updated_at': now,
                    'books': books,
                }
                save_json(dest_path, payload)
                items_by_category[slug] = books
                print(f'  [bookbub] {slug}: {len(books)} deals saved')
            else:
                print(f'  [bookbub] {slug}: 0 deals returned (keeping existing cache if any)')
                items_by_category[slug] = []
        except Exception as e:
            print(f'  [bookbub] {slug}: ERROR {e}')
            items_by_category[slug] = []
        time.sleep(0.3)

    meta = generate_metadata('BookBub Deals', items_by_category)
    save_json(os.path.join(out_folder, 'meta.json'), meta)
    print(f'  [bookbub] meta.json saved ({meta["total_books"]} total deals)')
