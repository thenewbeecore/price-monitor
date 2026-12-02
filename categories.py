"""Category codes used in the kolkostruva.bg open data.

The CSV files only contain a numeric category (1-101); there is no official
name list inside the archive. Names below were derived from the product names
found under each code in the 2026-12-01 data.

NOTE: 86-101 (pharmacy) are best-effort guesses - check/adjust them.
"""

CATEGORIES = {
    # --- Bakery
    1: ("Хляб бял", "White bread"),
    2: ("Хляб Добруджа", "Dobrudzha bread"),
    3: ("Хляб ръжен / специален", "Rye & specialty bread"),
    4: ("Хляб типов", "Standard 'tipov' bread"),
    5: ("Точени кори", "Filo pastry sheets"),
    # --- Dairy
    6: ("Прясно мляко", "Fresh milk"),
    7: ("Кисело мляко", "Yogurt"),
    8: ("Бяло сирене (насипно)", "White brined cheese (loose)"),
    9: ("Краве сирене (пакетирано)", "Cow cheese (packed)"),
    10: ("Кашкавал (насипен)", "Kashkaval (loose)"),
    11: ("Кашкавал (пакетиран)", "Kashkaval (packed)"),
    12: ("Краве масло", "Butter"),
    13: ("Извара (насипна)", "Cottage cheese (loose)"),
    14: ("Извара (пакетирана)", "Cottage cheese (packed)"),
    # --- Meat & deli
    15: ("Пиле цяло", "Whole chicken"),
    16: ("Пилешко филе", "Chicken fillet"),
    17: ("Пилешко бутче", "Chicken drumstick"),
    18: ("Свинска плешка", "Pork shoulder"),
    19: ("Свински бут", "Pork leg"),
    20: ("Свинско филе / шол", "Pork fillet / loin"),
    21: ("Свински врат", "Pork neck"),
    22: ("Свинско за готвене", "Pork for cooking"),
    23: ("Телешки шол", "Beef shank"),
    24: ("Телешко за готвене", "Beef for cooking"),
    25: ("Кайма", "Minced meat"),
    26: ("Кренвирши", "Frankfurters"),
    27: ("Колбаси и шунка", "Sausages & ham"),
    28: ("Салам и шпек", "Salami & spek"),
    # --- Fish & eggs
    29: ("Риба замразена", "Frozen fish"),
    30: ("Риба прясна", "Fresh fish"),
    31: ("Яйца М", "Eggs size M"),
    32: ("Яйца L", "Eggs size L"),
    # --- Pantry
    33: ("Боб", "Dry beans"),
    34: ("Леща", "Lentils"),
    35: ("Ориз", "Rice"),
    36: ("Макарони", "Pasta"),
    37: ("Спагети", "Spaghetti"),
    38: ("Захар", "Sugar"),
    39: ("Сол", "Salt"),
    40: ("Брашно тип 500", "Flour type 500"),
    41: ("Брашно екстра", "Flour extra"),
    42: ("Слънчогледово олио", "Sunflower oil"),
    43: ("Маслиново масло", "Olive oil"),
    44: ("Оцет винен", "Wine vinegar"),
    45: ("Оцет ябълков", "Apple vinegar"),
    46: ("Боб консервиран", "Canned beans"),
    47: ("Грах консервиран", "Canned peas"),
    48: ("Домати консервирани", "Canned tomatoes"),
    49: ("Лютеница", "Lyutenitsa"),
    # --- Fruit & veg
    50: ("Лимони", "Lemons"),
    51: ("Портокали", "Oranges"),
    52: ("Банани", "Bananas"),
    53: ("Ябълки", "Apples"),
    54: ("Домати", "Tomatoes"),
    55: ("Кромид лук", "Onions"),
    56: ("Моркови", "Carrots"),
    57: ("Зеле", "Cabbage"),
    58: ("Краставици", "Cucumbers"),
    59: ("Чесън", "Garlic"),
    60: ("Гъби", "Mushrooms"),
    61: ("Картофи", "Potatoes"),
    62: ("Маслини", "Olives"),
    # --- Baby
    63: ("Бебешка каша", "Baby cereal"),
    64: ("Бебешко пюре", "Baby purée"),
    65: ("Адаптирано мляко", "Infant formula"),
    # --- Sweets & snacks
    66: ("Бисквити", "Biscuits"),
    67: ("Кроасани", "Croissants"),
    68: ("Банички и баници", "Pastries"),
    69: ("Шоколад", "Chocolate"),
    # --- Drinks & tobacco
    70: ("Кафе мляно", "Ground coffee"),
    71: ("Кафе на зърна", "Coffee beans"),
    72: ("Чай", "Tea"),
    73: ("Минерална вода", "Mineral water"),
    74: ("Бира", "Beer"),
    75: ("Вино бяло", "White wine"),
    76: ("Вино червено", "Red wine"),
    77: ("Ракия", "Rakia"),
    78: ("Цигари", "Cigarettes"),
    # --- Household & personal care
    79: ("Препарат за съдове", "Dish soap"),
    80: ("Четка за зъби", "Toothbrush"),
    81: ("Паста за зъби", "Toothpaste"),
    82: ("Шампоан", "Shampoo"),
    83: ("Сапун", "Soap"),
    84: ("Мокри кърпи", "Wet wipes"),
    85: ("Тоалетна хартия", "Toilet paper"),
    # --- Pharmacy (names inferred, verify)
    86: ("Аптека: храносмилане", "Pharmacy: digestion"),
    87: ("Аптека: спазмолитици", "Pharmacy: antispasmodics"),
    88: ("Аптека: слабителни", "Pharmacy: laxatives"),
    89: ("Аптека: при диария", "Pharmacy: anti-diarrhoea"),
    90: ("Аптека: кожни / гъбички", "Pharmacy: skin / antifungal"),
    91: ("Аптека: алергия / сърбеж", "Pharmacy: allergy / itch"),
    92: ("Аптека: антисептици", "Pharmacy: antiseptics"),
    93: ("Аптека: ваксини", "Pharmacy: vaccines"),
    94: ("Аптека: обезболяващи", "Pharmacy: painkillers"),
    95: ("Аптека: гелове за болки", "Pharmacy: pain gels"),
    96: ("Аптека: болка / температура", "Pharmacy: pain / fever"),
    97: ("Аптека: спрейове за нос", "Pharmacy: nasal sprays"),
    98: ("Аптека: за гърло", "Pharmacy: throat"),
    99: ("Аптека: кашлица / грип", "Pharmacy: cough & cold"),
    100: ("Аптека: антихистамини", "Pharmacy: antihistamines"),
    101: ("Аптека: капки за уши", "Pharmacy: ear drops"),
}

# (first_id, last_id, group_key, bg, en)
GROUPS = [
    (1, 5, "bakery", "Хляб и тестени", "Bakery"),
    (6, 14, "dairy", "Млечни", "Dairy"),
    (15, 28, "meat", "Месо и колбаси", "Meat & deli"),
    (29, 32, "fish_eggs", "Риба и яйца", "Fish & eggs"),
    (33, 49, "pantry", "Хранителни стоки", "Pantry"),
    (50, 62, "produce", "Плодове и зеленчуци", "Fruit & veg"),
    (63, 65, "baby", "Бебешки", "Baby"),
    (66, 69, "snacks", "Сладки и закуски", "Sweets & snacks"),
    (70, 78, "drinks", "Напитки и тютюн", "Drinks & tobacco"),
    (79, 85, "household", "Дом и хигиена", "Household & care"),
    (86, 101, "pharmacy", "Аптека", "Pharmacy"),
]

# Categories used for the headline "food basket" number (everything edible/drinkable)
FOOD_BASKET = set(range(1, 78))


def group_of(cat_id: int):
    for lo, hi, key, bg, en in GROUPS:
        if lo <= cat_id <= hi:
            return key, bg, en
    return "other", "Други", "Other"
