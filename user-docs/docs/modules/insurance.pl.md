# Ubezpieczenia {#insurance}

!!! note "Tłumaczenie maszynowe"
    Ta strona została przetłumaczona maszynowo z języka angielskiego i nie została jeszcze sprawdzona. Jeśli coś jest niejasne, obowiązuje wersja angielska (język zmienisz u góry).

Moduł ubezpieczeń zapisuje, jakie ubezpieczenia ma każda działka przez
stowarzyszenie -- ubezpieczenie NNW, ubezpieczenie mienia lub cokolwiek
innego oferuje stowarzyszenie -- i nalicza je **z góry** z roczną fakturą.
Ubezpieczenia i ich pakiety tworzysz samodzielnie. Umowa działki obowiązuje
z roku na rok, dopóki jej nie zmienisz lub nie zakończysz.

!!! info "Kto może z tego korzystać"
    Członkowie zarządu i administratorzy zawsze mają pełny dostęp. Inni
    użytkownicy potrzebują grupy, która nadaje uprawnienia do
    **Ubezpieczenia** (zob. [Grupy](../administration/groups.md)):

    - **Odczyt** -- oglądanie wszystkich stron modułu i pobieranie
      eksportu CSV.
    - **Zapis** -- zmiana ubezpieczeń, pakietów, cen i umów.
    - **Usuwanie** -- usuwanie ubezpieczeń, pakietów, cen i błędnie
      wpisanych umów.

    Moduł włącza się przełącznikiem **Zarządzanie ubezpieczeniami** w
    [Włączaniu i wyłączaniu modułów](../administration/modules.md).
    Domyślnie jest włączony.

Moduł znajdziesz w nawigacji pod **Ubezpieczenia**, z pozycjami
**Przegląd**, **Działki**, **Konfiguracja** i **Rozliczenie**.

## Jak to działa {#how-it-works}

1. W [Konfiguracji](#configuration) dodajesz ubezpieczenia, ich pakiety i
   ceny.
2. Na [stronie ubezpieczenia działki](#parcel-insurance-page) dodajesz
   umowę: pakiet i datę początku. Ogólna składka nie wymaga umów.
3. Roczna [seria faktur](finances/invoice-runs.md) nalicza ubezpieczenie za
   **następny** rok.

**Płatność z góry.** Seria faktur za rok 2026 nalicza wodę, prąd i prace
społeczne z 2026 roku, ale ubezpieczenie za rok **2027**. Jeśli pierwsza
umowa działki zaczyna się w trakcie roku, np. w maju 2027, ten rok jest
doliczany do następnej rocznej faktury w pełnej cenie.

**Zmiany tylko od 1 stycznia.** Rozpoczęty rok jest już opłacony, dlatego
inny pakiet lub rezygnacja z ubezpieczenia obowiązuje zawsze od 1 stycznia.

**Nowi dzierżawcy.** Umowa należy do działki i przy zmianie dzierżawcy
obowiązuje dalej; poprzedni dzierżawca zapłacił za cały rok. Działka ma
wtedy oznaczenie **Do sprawdzenia**, dopóki nie poprawisz lub nie
potwierdzisz umowy.

### Jak obliczany jest koszt {#how-the-cost-is-calculated}

Dla każdego pakietu wybierasz **Sposób naliczania**:

| Sposób naliczania | Ile płaci działka |
|---|---|
| **Kwota stała za działkę** | Cenę, raz za każdą działkę z tym pakietem. |
| **Kwota stała za osobę** | Cenę za każdą osobę zaznaczoną jako ubezpieczona. |
| **Za gospodarstwo domowe i osoby dodatkowe** | Cenę raz, jeśli co najmniej jedna osoba z gospodarstwa domowego jest zaznaczona jako ubezpieczona, oraz cenę z pola **Cena za osobę dodatkową** za każdą zaznaczoną osobę spoza gospodarstwa. |
| **Ogólna składka (podzielona równo na wszystkie działki)** | Równą część wpisanej kwoty łącznej. Płacą ją wszystkie wydzierżawione działki, bez umów. |

**Przykład:** ubezpieczona jest para mieszkająca pod tym samym adresem i
współdzierżawca mieszkający gdzie indziej. Przy 20,00 za osobę płacą
3 × 20,00 = **60,00**. Przy 20,00 za gospodarstwo domowe i 8,00 za osobę
dodatkową płacą 20,00 + 1 × 8,00 = **28,00**.

**Ogólna składka:** użyj jej, jeśli stowarzyszenie ma jedną polisę dla
wszystkich. Przy kwocie łącznej 500,00 i 100 wydzierżawionych działkach
każda płaci 5,00. Wpisz ją przed utworzeniem rocznych faktur: jest naliczana
raz w roku, z pierwszą serią, którą zatwierdzisz.

Osoba, która opuściła działkę lub stowarzyszenie, nie jest liczona od
następnego roku.

### Kto liczy się jako gospodarstwo domowe {#who-counts-as-the-household}

Parcella patrzy na obecnych dzierżawców działki -- osoby, których
dzierżawa jest obecna, a członkostwo nie zakończyło się ani nie zostało
usunięte -- i porównuje ich adresy (ulica, kod pocztowy i miejscowość;
wielkie litery i dodatkowe spacje nie mają znaczenia).

- Największa grupa dzierżawców pod tym samym adresem to **gospodarstwo
  domowe**. Jeśli dwie grupy są tej samej wielkości, wygrywa pierwsza
  znaleziona.
- Wszyscy pozostali są wymienieni jako **pozostali członkowie działki**,
  których można dodatkowo ubezpieczyć po cenie za osobę dodatkową.
- Dzierżawca bez zapisanego adresu nigdy nie tworzy gospodarstwa
  domowego z nikim, nawet z innym dzierżawcą, który też nie ma adresu.
- Działka z tylko jednym dzierżawcą: ta osoba jest gospodarstwem
  domowym, z adresem czy bez.

!!! tip "Utrzymuj spójne adresy"
    „Główna 5” i „ul. Główna 5” to dla Parcelli różne adresy. Jeśli para
    pojawia się jako gospodarstwo domowe plus „pozostały członek
    działki”, sprawdź pisownię w obu rekordach członków.

W nowej umowie gospodarstwo domowe jest zaznaczone jako ubezpieczone. Od tej
chwili liczą się zaznaczenia, a nie adresy: osoba, która dołączy później,
nie jest ubezpieczona, dopóki jej nie zaznaczysz.

## Przegląd {#overview}

![Przegląd](../assets/screenshots/insurance/overview.png)

| Pole / przycisk | Do czego służy |
|---|---|
| Wybór roku (u góry po prawej) | Przełącza wszystkie liczby na inny rok. Na początku pokazuje najnowszy rok z cenami, ale nigdy miniony. |
| Ostrzeżenie o nowych dzierżawcach | Ile działek ma oznaczenie **Do sprawdzenia**. **Pokaż** otwiera [listę działek](#parcels) tylko z nimi. |
| Ostrzeżenie o cenach | Ile umów nie ma ceny na ten rok ani na wcześniejszy. Nie są naliczane. |
| Jeden kafelek na ubezpieczenie | Liczba ubezpieczonych działek i suma ich kosztów, razem z ogólną składką. Działka, na której ubezpieczone są tylko osoby dodatkowe, nie liczy się jako ubezpieczona. |
| **Konfiguracja**, **Zarządzaj działkami**, **Rozliczenie roczne** | Otwierają strony opisane poniżej. |

## Działki {#parcels}

![Działki](../assets/screenshots/insurance/parcels-list.png)

**Ubezpieczenia → Działki** pokazuje wszystkie aktywne działki z ich umowami
i kosztami w jednym roku. Wypowiedziane działki też są na liście, oznaczone
**wypowiedziana**, bo zakończenie dzierżawy samo nie wypowiada umowy
ubezpieczenia.

| Pole / kolumna | Do czego służy |
|---|---|
| Rok | Wyświetlany rok. |
| Filtr ubezpieczeń | Wszystkie działki, działki z określonym ubezpieczeniem lub bez niego albo z określonym pakietem. |
| **Tylko do sprawdzenia** | Tylko działki z oznaczeniem **Do sprawdzenia**. |
| **Działka** | Numer działki z linkiem do jej strony ubezpieczenia. Kliknij nagłówek, aby posortować. |
| Jedna kolumna na ubezpieczenie | Pakiet. „(+1)” to liczba osób dodatkowych. Znak ostrzegawczy oznacza, że pakiet nie ma jeszcze ceny. |
| **Koszt całkowity** | Łączny koszt działki w roku. Kliknij nagłówek, aby posortować. |
| **Suma** | Liczba ubezpieczonych działek na ubezpieczenie i łączny koszt działek na liście. |

## Strona ubezpieczenia działki {#parcel-insurance-page}

![Strona ubezpieczenia działki](../assets/screenshots/insurance/detail.png)

Jedna karta na ubezpieczenie, z umowami działki od najnowszej. **Poprzedni**
i **Następny** przechodzą między działkami w kolejności ich numerów
(++ctrl+left++ i ++ctrl+right++).

**Dodawanie umowy:** wybierz **Pakiet** i **Początek**, zaznacz ubezpieczone
osoby, jeśli cena zależy od osób, i kliknij **Dodaj umowę**.

| Pole / przycisk | Do czego służy |
|---|---|
| **Popraw lub potwierdź** | Zmienia pakiet, początek lub ubezpieczone osoby bieżącej umowy i usuwa oznaczenie **Do sprawdzenia**. Gdy umowa jest już na zatwierdzonej fakturze, można zmienić tylko osoby. |
| **Zmień lub zakończ** | Inny pakiet lub **Bez ubezpieczenia (zakończ umowę)**, od 1 stycznia wpisanego roku. Ubezpieczone osoby są przejmowane. |
| **Cofnij zakończenie** | Zakończona umowa obowiązuje dalej. |
| **Usuń (błędny wpis)** | Usuwa umowę, która nigdy nie została naliczona. Jeśli zastąpiła inną, tamta obowiązuje dalej. |
| **Razem {year}** | Koszt działki w roku, za wszystkie ubezpieczenia. |

## Konfiguracja {#configuration}

![Konfiguracja](../assets/screenshots/insurance/configuration.png)

Dodaj ubezpieczenie przyciskiem **Dodaj ubezpieczenie**, a potem jego pakiety
przyciskiem **Dodaj pakiet**. Przycisk z ptaszkiem w wierszu zapisuje jego
zmiany.

| Pole / przycisk | Do czego służy |
|---|---|
| Wybór roku (u góry po prawej) | Rok, od którego obowiązują wpisywane ceny. |
| **Pakiet** | Nazwa pakietu. |
| **Sposób naliczania** | Jak naliczana jest cena. Zob. [Jak obliczany jest koszt](#how-the-cost-is-calculated). |
| **Cena od {year}** | Ile pakiet kosztuje rocznie: za działkę, osobę lub gospodarstwo domowe albo kwota łączna ogólnej składki. Jeśli cena pochodzi z wcześniejszego roku, jest on podany pod nią. |
| **Cena za osobę dodatkową** | Tylko przy **Za gospodarstwo domowe i osoby dodatkowe**. |
| **Kolejność** | Najpierw najniższa liczba, potem według nazwy. |
| Przycisk ze strzałką | Usuwa cenę na ten rok, więc znów obowiązuje wcześniejsza. |
| Przycisk z koszem | Usuwa pakiet lub ubezpieczenie. Niemożliwe, dopóki działki mają na nie umowy, także minione, lub gdy ogólna składka została już naliczona. |

!!! tip "Ceny na nowy rok"
    Jeśli ubezpieczyciel zmieni ceny, wybierz nowy rok i wpisz je przed
    utworzeniem rocznych faktur. Jeśli nic się nie zmienia, nie musisz nic
    robić: ostatnia cena obowiązuje dalej.

## Rozliczenie roczne {#annual-report}

![Rozliczenie roczne](../assets/screenshots/insurance/evaluation.png)

**Ubezpieczenia → Rozliczenie** pokazuje wszystkie umowy z danego roku z ich
kosztami oraz ogólne składki z kwotą łączną. Porównasz tu sumy z rachunkiem
ubezpieczyciela. Możesz filtrować według roku, ubezpieczenia i pakietu oraz
z osobami dodatkowymi lub bez nich. **Ubezpieczone działki** liczy każdą
działkę raz, niezależnie od liczby umów.

**Eksport CSV** pobiera listę tak, jak jest aktualnie przefiltrowana, jako
plik rozdzielany średnikami z przecinkiem dziesiętnym.

## Powiązane {#related}

- [Działki](parcels.md) -- dzierżawy i wypowiedzenia, które decydują,
  kto pojawia się na stronie ubezpieczenia działki
- [Członkowie](members.md) -- adresy używane do wykrywania gospodarstwa
  domowego
- [Serie faktur](finances/invoice-runs.md) -- fakturowanie ubezpieczenia
  z roczną fakturą
- [Grupy](../administration/groups.md) -- nadanie skarbnikowi dostępu do
  tego modułu
