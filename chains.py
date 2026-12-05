"""Which chains in the open data belong to which store icon.

key  = lower-case file name of the icon in res://icons/markets (billa.png -> "billa")
value = (label, [exact chain names as they appear in the data after cleaning])
Several legal entities of one brand can be listed - they are merged.
"""

CHAIN_MAP = {
    "billa": ("Billa", ["Билла"]),
    "bulmag": ("BulMag", ["BulMag"]),
    "burleks": ("Burleks", ["Бурлекс"]),
    "ebag": ("eBag", ["eBag"]),
    "fantastiko": ("Fantastiko", ["ФАНТАСТИКО"]),
    "hitmax": ("HIT-MAX", ["HIT-MAX"]),
    "janet": ("Janet", ["ТЪРГОВСКА ВЕРИГА ЖАНЕТ", "Хипермаркет Жанет"]),
    "kam": ("KAM", ["KAM"]),
    "kaufland": ("Kaufland", ["Кауфланд България"]),
    "lidl": ("Lidl", ["Лидл България"]),
    "metro": ("Metro", ["Метро България"]),
    "tmarket": ("T Market", ["T Market"]),
}

# only food/goods categories (86-101 are pharmacy items)
MAX_CATEGORY = 85
