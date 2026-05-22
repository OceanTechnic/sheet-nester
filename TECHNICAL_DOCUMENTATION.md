# Technická Dokumentácia

## 1. Popis problému

Projekt rieši praktický problém rozmiestnenia DXF dielov na plechový polotovar tak, aby sa:

- zachovala kompatibilita materiálu a hrúbky,
- minimalizoval odpad materiálu,
- vypočítala orientačná cena využitého a odpadového materiálu,
- vygeneroval vizuálny výstup pre obsluhu.

Typický problém v malosériovej výrobe je, že operátor má k dispozícii viac dielov vo formáte DXF, ale rozloženie na plech robí ručne. To je pomalé, nepresné a zle škáluje pri väčšom počte kusov. Cieľom aplikácie je tento proces zautomatizovať a sprístupniť cez jednoduché GUI a REST API.

## 2. Cieľ riešenia

Cieľom projektu je vytvoriť desktopovo/webovo použiteľný nástroj v jazyku Python, ktorý:

- eviduje diely a plechy,
- načíta 2D geometriu z DXF súborov,
- spustí nesting úlohu nad zvoleným plechom,
- vypočíta rozloženie dielov,
- zobrazí výsledné metriky a vizuálny náhľad,
- exportuje výsledok do SVG a DXF.

Projekt je navrhnutý ako proof of concept pre semestrálnu prácu, nie ako produkčný CAM systém.

## 3. Návrh riešenia a architektúra

Architektúra je rozdelená na backend, perzistenciu dát, optimalizačné jadro a frontend.

### 3.1 Backend

Backend je implementovaný vo `FastAPI` a poskytuje REST rozhranie pre správu dielov, plechov a nesting jobov.

Hlavné vstupné body:

- `main.py` spúšťa aplikáciu,
- `app/api.py` definuje HTTP endpointy,
- `app/services.py` obsahuje aplikačnú logiku.

### 3.2 Dáta a perzistencia

Perzistencia je riešená cez `SQLite`.

Použité entity:

- `parts` pre evidenciu dielov,
- `sheets` pre evidenciu plechov,
- `jobs` pre históriu nesting úloh,
- `job_items` pre položky konkrétneho jobu.

Implementácia databázovej vrstvy:

- `app/database.py`
- `app/repository.py`

### 3.3 Optimalizačné jadro

Optimalizácia je implementovaná v `app/nesting.py`. Algoritmus pracuje heuristicky:

- z DXF načíta polygón dielu,
- pripraví varianty rotácie,
- vytvorí populáciu chromozómov,
- vyhodnocuje rozloženia pomocou genetického algoritmu,
- porovnáva kvalitu kandidátov podľa obálky, pomeru strán a voľnej plochy,
- po nájdení riešenia vygeneruje výsledné umiestnenia.

### 3.4 Frontend

Frontend je implementovaný v `React` a slúži ako obsluha systému:

- správa dielov,
- správa plechov,
- spustenie jobu,
- sledovanie progresu,
- zobrazenie výsledkov.

Kľúčový stav aplikácie je v:

- `gui/src/lib/app-context.tsx`

## 4. Použité technológie a zdôvodnenie výberu

### 4.1 Python

Python bol povinný podľa zadania a je vhodný pre:

- prácu s geometriou,
- rýchly vývoj API,
- implementáciu heuristických algoritmov,
- jednoduchú prácu so súbormi a SQLite.

### 4.2 FastAPI

Použitý na implementáciu REST API, pretože:

- má jednoduchú definíciu endpointov,
- dobre spolupracuje s `Pydantic`,
- je vhodný na prototypovanie a testovanie.

### 4.3 SQLite

Použitá ako ľahká databáza bez potreby samostatného servera. Pre semestrálny projekt je vhodná tým, že:

- sa jednoducho nasadzuje,
- nevyžaduje externú infraštruktúru,
- postačuje na evidenciu dielov, plechov a histórie jobov.

### 4.4 ezdxf

Knižnica `ezdxf` sa používa na čítanie DXF súborov a extrakciu entít, ako sú:

- `LINE`,
- `LWPOLYLINE`,
- `POLYLINE`,
- `ARC`,
- `CIRCLE`,
- `ELLIPSE`,
- `SPLINE`.

### 4.5 Shapely

Knižnica `Shapely` sa používa na:

- reprezentáciu polygonálnej geometrie,
- rotáciu a transláciu dielov,
- testovanie kolízií,
- výpočet obrysov a rozmerov.

### 4.6 React

React frontend bol zvolený pre rýchle zostavenie používateľského rozhrania a pohodlné zobrazovanie stavu jobov a výsledkov.

## 5. Vstupné dáta a ich štruktúra

Systém pracuje s realistickými technickými dátami:

- DXF súbory dielov v priečinku `dxf/`,
- ukážkové súbory v `demo_dxf/`,
- počiatočné dáta v `parts.yaml`.

Každý diel obsahuje najmä:

- názov,
- materiál,
- hrúbku,
- počet kusov,
- cestu k DXF,
- vypočítanú plochu a rozmery.

Každý plech obsahuje:

- názov,
- materiál,
- hrúbku,
- šírku,
- výšku,
- cenu.

### 5.1 Predspracovanie dát

Pri načítaní DXF prebieha:

- prevod DXF entít na čiarové segmenty,
- polygonizácia geometrie,
- výber hlavného polygónu,
- normalizácia do počiatku súradnicovej sústavy,
- výpočet šírky, výšky a plochy.

Implementácia je v:

- `app/geometry.py`

### 5.2 Validácia dát

Validácia prebieha na viacerých úrovniach:

- API validuje vstupy cez `Pydantic` modely v `app/models.py`,
- upload súboru povoľuje iba `.dxf`,
- nesting job vyžaduje zhodný materiál a hrúbku dielov a plechu,
- pri nepodporovanej alebo prázdnej geometrii sa vyhodí chyba.

## 6. Workflow aplikácie

Hlavný workflow je nasledovný:

1. Používateľ pridá diel alebo využije predimportované vzorové dáta.
2. Backend načíta DXF a vypočíta geometriu dielu.
3. Používateľ založí plech s rozmermi a cenou.
4. Používateľ spustí nesting job nad zvoleným plechom a zvolenými dielmi.
5. Backend uloží job do databázy a spustí jeho spracovanie na background threade.
6. Algoritmus pripraví geometriu, otestuje kandidátne rozloženia a nájde najlepšie riešenie.
7. Výsledok sa uloží ako:
   - metriky do databázy,
   - SVG náhľad,
   - exportovaný DXF.
8. Frontend priebežne polluje stav jobu a po dokončení zobrazí výsledky.

## 7. Popis implementácie

### 7.1 API vrstva

`app/api.py` poskytuje endpointy:

- `/api/parts` pre CRUD nad dielmi,
- `/api/sheets` pre CRUD nad plechmi,
- `/api/jobs/nest` pre vytvorenie nesting jobu,
- `/api/jobs` a `/api/jobs/{job_id}` pre históriu a detail jobov,
- `/files/{path}` pre sprístupnenie SVG a DXF výstupov.

### 7.2 Servisná vrstva

`app/services.py` rieši:

- import počiatočných dát z `parts.yaml`,
- ukladanie uploadnutých DXF súborov,
- generovanie SVG preview dielu,
- vytváranie a spracovanie nesting jobov,
- výpočet metrík spotreby materiálu.

Job sa spracováva asynchrónne pomocou `threading.Thread`, aby API neblokovalo HTTP request pri dlhšom výpočte.

### 7.3 Geometrická vrstva

`app/geometry.py` konvertuje DXF geometriu na polygonálny model. Oblúky, elipsy a spline krivky sa aproximujú vzorkovaním bodov. Výsledkom je `PartGeometry`, ktoré obsahuje:

- originálny polygón,
- normalizovaný polygón,
- rozmery,
- plochu,
- slučky pre export a vizualizáciu.

### 7.4 Nesting algoritmus

`app/nesting.py` implementuje geneticky inšpirovaný heuristický prístup.

Hlavné časti:

- `PlacementInput` definuje vstup pre výpočet,
- `_prepare_items()` rozbalí množstvá dielov na jednotlivé inštancie,
- `RotatedVariant` reprezentuje jednu rotáciu dielu,
- `_initial_population()` pripraví počiatočnú populáciu,
- `_ordered_crossover()` vytvára potomka kombináciou dvoch rodičov,
- `_mutate()` mení poradie alebo rotácie,
- `_decode_layout()` prevádza chromozóm na konkrétne rozloženie,
- `_layout_score()` porovnáva kvalitu riešení,
- `nest_parts()` riadi celý výpočet.

Použité kritériá hodnotenia:

- plocha obálky rozloženia,
- penalizácia nevyváženého pomeru strán,
- nevyužitá plocha v obálke,
- penalizácia podľa výšky alebo rozšírenia rozloženia.

### 7.5 Optimalizácia výkonu vykonaná počas vývoja

Počas testovania sa ukázalo, že výkon genetického algoritmu výrazne klesá pri vyššom počte inštancií dielov. Preto bola vykonaná optimalizácia v `app/nesting.py`.

Najdôležitejšie zmeny:

- počas hľadania sa už negenerujú kompletné DXF/SVG slučky pre každý kandidátny bod,
- slučky sa dopočítajú až pre finálne najlepšie rozloženie pomocou `_populate_layout_loops()`,
- kontrola kolízií používa už predpočítané zúžené footprinty, namiesto opakovaného `buffer()` nad už umiestnenými dielmi,
- rovnaký princíp bol použitý aj v rýchlom režime pre identické diely.

Tým sa znížil zbytočný výpočtový overhead v najvnútornejšej slučke algoritmu. Ide o optimalizáciu vykonanej implementácie, nie o zmenu zadania alebo funkcionality.

## 8. Ošetrenie chýb

Projekt obsahuje základné ošetrenie chýb:

- neexistujúci diel alebo plech vracia `404`,
- neplatný vstup alebo nekompatibilný materiál/hrúbka vracia `400`,
- pokus o zmazanie záznamu použitého v histórii jobov vracia `409`,
- nepodporovaná alebo prázdna DXF geometria vyhodí výnimku,
- zlyhanie nestingu sa uloží do jobu so stavom `failed`.

Používateľ tak dostáva spätnú väzbu aj pri neúspešnom výpočte.

## 9. Výsledky a vizualizácie

Výstup aplikácie obsahuje:

- zoznam umiestnených dielov,
- percento využitia plechu,
- percento odpadu,
- cenu využitého materiálu,
- cenu odpadu,
- SVG náhľad rozloženia,
- DXF export výsledného nesting layoutu.

### 9.1 Vizualizácie v projekte

Projekt používa tieto vizuálne výstupy:

- SVG preview jednotlivých dielov,
- SVG preview finálneho rozloženia na plechu,
- tabuľkové zobrazenie placementov a metrík vo fronte GUI,
- progres jobu počas výpočtu.

Ak bude dokumentácia odovzdávaná vo finálnej podobe pre predmet, odporúča sa doplniť:

- screenshot hlavného rozhrania aplikácie,
- screenshot výsledného nestingu,
- krátku tabuľku s porovnaním `sheet_area`, `used_area`, `waste_area`, `used_percent`.

### 9.2 Interpretácia výsledkov

Aplikácia dokáže pre menšie a stredne veľké vstupy automaticky nájsť použiteľné rozloženie a vypočítať ekonomické metriky. Výsledky sú vhodné na:

- porovnanie efektivity rôznych plechov,
- orientačný odhad odpadu,
- rýchlu prípravu podkladov pre ďalšie spracovanie.

Presnosť výsledku závisí od:

- kvality vstupných DXF dát,
- zvoleného kroku rotácie,
- počtu dielov,
- schopnosti heuristiky nájsť dobré lokálne optimum.

## 10. Diskusia

### 10.1 Čo fungovalo

- kombinácia `FastAPI + SQLite + React` je dostatočná pre funkčný prototyp,
- automatické načítanie a normalizácia DXF funguje pre bežné 2D tvary,
- genetický algoritmus je použiteľný pre realistické školské scenáre,
- export SVG a DXF dáva okamžite použiteľný výsledok.

### 10.2 Limity riešenia

- nejde o priemyselný nesting engine,
- pri väčšom počte dielov výkon stále rastie nepriaznivo,
- aktuálne spracovanie používa jeden background thread na job,
- vyhodnocovanie populácie ešte nie je paralelizované cez viac procesov,
- nie všetky komplikované DXF prípady sú ošetrené,
- chýbajú automatizované benchmarky a testy kvality layoutu.

### 10.3 Možné rozšírenia

- paralelizácia hodnotenia chromozómov cez `multiprocessing`,
- lepšie skórovanie podľa hustoty osadenia a rezacích ciest,
- podpora pokročilejších obmedzení výroby,
- filtrovanie dielov podľa technológie, materiálu a batchov,
- detailnejšia analytika a grafy nad históriou jobov.

## 11. Záver

Projekt splnil cieľ vytvoriť funkčný Python nástroj na evidenciu dielov a automatické geometrické vnáranie DXF dielov na plech. Riešenie obsahuje:

- spracovanie vstupných dát,
- validáciu a ošetrenie chýb,
- výpočtové jadro založené na heuristickej optimalizácii,
- vizualizácie a export výsledkov,
- jednoduché GUI pre používateľa.

Z inžinierskeho pohľadu je najdôležitejšie, že aplikácia nerieši iba CRUD nad dátami, ale skutočný optimalizačný problém s geometrickým spracovaním. Počas implementácie bol identifikovaný aj výkonový problém genetického algoritmu a bola vykonaná konkrétna optimalizácia kritickej časti výpočtu.

## 12. Referencie na implementáciu

Prepojenie dokumentácie na zdrojový kód:

- `main.py` - spustenie backendu
- `app/api.py` - REST API
- `app/models.py` - validačné modely
- `app/database.py` - inicializácia SQLite a prístup k databáze
- `app/repository.py` - CRUD operácie nad entitami
- `app/services.py` - aplikačná logika a spracovanie jobov
- `app/geometry.py` - načítanie a spracovanie DXF geometrie
- `app/nesting.py` - heuristický nesting algoritmus
- `gui/src/lib/app-context.tsx` - frontend stav a komunikácia s API
- `parts.yaml` - počiatočné dáta
- `demo_dxf/` a `dxf/` - ukážkové a uložené DXF dáta
