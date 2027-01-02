// The parts of Australia and of the United States, each with words that its regions have in the library, and its places: a search that
// finds every drawing from there and no other, the work they were cut from, and the name of the place where the search is not one.
// The build stops when a search finds a drawing from somewhere else.
export const AUSTRALIA = [
  ['Pilbara, Western Australia', /Pilbara/, [['Murujuga', 'Lorblanchet 2018'], ['Port Hedland', 'McCarthy 1962'], ['Depuch Island', 'McCarthy 1961, Mallery 1893'], ['Gallery Hill, Woodstock-Abydos', 'Mountford 1965'],
    ['Hooley Station', 'Wright 1964'], ['Hamersley Station', 'Wright 1964'], ['Madabarena Pool, Sherlock', 'Wright 1964'], ['Drungana Creek, Chirritta', 'Wright 1964'], ['Yandagoodgie Rockhole', 'Wright 1964']]],
  ['The rest of Western Australia', /Western Australia/, [['Kybra', 'Gunn and others 2011'], ['Boom Boom Spring, Waldburg Range', 'McCaskill 1968'], ['Nyimundum Rock', 'Love 1930'], ['Worrora Country', 'Love 1930'], ['Koon-gurum', 'Love 1930']]],
  ['Northern Territory', /Northern Territory/, [['Nawarla Gabarnmang', 'Gunn 2016'], ['Yingalarri', 'David and others 1990'], ['Mirarr Country', 'David and others 2017'], ['Sleisbeck', 'Mountford 1958'],
    ['Tomsons Rockhole', 'Mountford 1955'], ['Kakadu', 'A source we cannot trace'], ['The Granites, Tanami', 'Mountford 1955'], ['Kata Tjuta', 'Mountford 1955']]],
  ['New South Wales', /New South Wales/, [['Mutawintji', 'McCarthy and Macintosh 1962'], ['Port Jackson and Broken Bay', 'Campbell 1899'], ['Flat Rocks Ridge', 'McCarthy 1956, McDonald 2008'], ['Conjola', 'McCarthy 1959'],
    ['Mathews Cave', 'Mathews 1897', 'Caves at Coolcalwin, Merroo, Bulga and Wareng Creek'], ['Manly Cove', 'Mathews 1897'], ['Kuring-gai', 'McCarthy 1959, Etheridge 1904'], ['Maroota', 'McCarthy 1959'], ['Waitara', 'McCarthy 1959'],
    ['Cowan', 'Mathews 1897, McDonald 2008'], ['Bobbin Head', 'Mathews 1897'], ['Bantry Bay', 'Mallery 1893']]],
  ['South Australia', /South Australia/, [['Yappala Hills, Hawker', 'Mountford 1957 to 1960'], ['Nackara Springs', 'Edwards 1965'], ['Gilmore Well, Blanche Harbor', 'Mountford 1957 to 1960'],
    ['Pitcairn', 'Edwards 1964', 'Pitcairn and Hillgrange Stations, Olary'], ['Mann Ranges', 'Mountford 1955', 'Musgrave and Mann Ranges'], ['Malkaia, Mount Serle', 'Hale and Tindale 1925'], ['Native Valley, Kanmantoo', 'Mountford 1957 to 1960'],
    ['Macclesfield', 'Mountford 1957 to 1960'], ['Harrison Creek, Tungkillo', 'Mountford 1957 to 1960'], ['Cook Hill, Mount Pleasant', 'Mountford 1957 to 1960'], ['Orroroo', 'Burrows 1967'],
    ['Owieandana', 'Hale and Tindale 1925', 'Malkia and Owieandana'], ['Wertaloona', 'Mountford 1957 to 1960']]],
  ['Queensland', /Queensland/, [['Bathurst Head', 'Hale and Tindale 1934'], ['Stanley Island', 'Hale and Tindale 1934'], ['Wakarma Shelter', 'Hale and Tindale 1934', 'Wakarma Shelter, Princess Charlotte Bay'], ['Wutulan Shelter', 'Hale and Tindale 1934', 'Wutulan Shelter, Flinders Island']]],
  ['Elsewhere in Australia', /^/, []]
];
export const STATES = [
  ['California', /^California/, [['Owens Valley', 'Von Werlhof 1965, Mallery 1893'], ['Tulare County', 'Steward 1929'], ['Modoc County', 'Steward 1929'], ['Riverside County', 'Steward 1929'], ['San Marcos Pass', 'Steward 1929, Mallery 1886 and 1893'],
    ['Little Lake', 'Steward 1929'], ['Orange Cove', 'Steward 1929'], ['Keeler', 'Steward 1929'], ['Cuyama', 'Steward 1929', 'East of Cuyama Valley'], ['Blairsden', 'Steward 1929'], ['Tule River', 'Mallery 1893', 'Painted Rock, Tule River'], ['Azusa Canyon', 'Mallery 1886 and 1893']]],
  ['Arizona', /^Arizona/, [['Tutuveni', 'Mallery 1886 and 1893', 'Tutuveni (Oakley Springs)'], ['Aztec Canyon', 'Steward 1929'], ['Kayenta', 'Kidder and Guernsey 1919', 'Kayenta region'], ['site 277', 'Steward 1929', 'Gila River'], ['site 271', 'Steward 1929', 'South of Phoenix'],
    ['Canyon Diablo', 'Mallery 1893'], ['First Mesa', 'Fewkes 1892', 'First Mesa, Hopi'], ['Casa Grande', 'Steward 1929'], ['Shinumo Canyon', 'Mallery 1893'], ['Pipe Spring', 'Mallery 1893'], ['Havasupai Canyon', 'Steward 1929']]],
  ['Nevada', /^Nevada/, [['Lagomarsino', 'Baumhoff, Heizer and Elsasser 1958'], ['Spirit Mountain', 'Mallery 1893', 'Spirit Mountain (Dead Mountain)'], ['Grapevine Canyon', 'Steward 1929'], ['Near Virginia City', 'Steward 1929'], ['Reveille', 'Mallery 1893'], ['Pershing County', 'Steward 1929', 'Star Canyon']]],
  ['Colorado', /^Colorado/, [['Mesa County', 'Cole 1987'], ['Montrose County', 'Cole 1987'], ['Shavano Valley', 'Cole 1987, McKern 1978'], ['Mesa Verde', 'McKern 1978'], ['Craig Moffat', 'McKern 1978', 'Craig, Moffat County'], ['Mancos Canyon', 'Mallery 1893']]],
  ['New Mexico', /New Mexico/, [['Navajo Reservoir', 'Schaafsma 1963'], ['San Juan River, below the La Plata', 'Mallery 1893'], ['El Morro', 'Mallery 1893', 'Inscription Rock, El Morro'], ['Zuni', 'Mallery 1893', 'Ojo de Benado, south of Zuni']]],
  ['Utah', /^Utah/, [['Glen Canyon', 'Mallery 1893', 'Mound Canyon, Glen Canyon'], ['Dirty Devil', 'Mallery 1893', 'Colorado River, below the Dirty Devil'], ['Cole Utah', 'Cole 1987', 'Indian Creek and Mill Creek Canyon'], ['Fool Creek Canyon', 'Mallery 1886 and 1893']]],
  ['Ohio', /^Ohio/, [['Barnesville', 'Mallery 1893'], ['Independence Stone', 'Mallery 1893'], ['Newark Track Rock', 'Mallery 1893']]],
  ['Pennsylvania', /^Pennsylvania/, [['Safe Harbor', 'Mallery 1893'], ['Indian God Rock', 'Mallery 1893'], ['Big Susquehanna', 'Mallery 1893', 'Big Indian Rock'], ['Little Susquehanna', 'Mallery 1893', 'Little Indian Rock'], ['Layton', 'Mallery 1893'], ['Millsboro', 'Mallery 1893']]],
  ['Maine', /^Maine/, [['Machias Bay', 'Mallery 1893', 'Clarks Point, Machias Bay']]],
  ['Wisconsin', /^Wisconsin/, [['Samuels Cave', 'Lewis 1889, Mallery 1893'], ['Trempealeau', 'Mallery 1893']]],
  ['Oregon', /^Oregon/, [['Standing Rock Ktá-i', 'Mallery 1893', 'Standing Rock (Ktá-i Tupákshi)']]],
  ['Washington', /^Washington/, [['Twana', 'Newcombe 1907']]],
  ['Other states', /^/, [['Oneida Arimo', 'Mallery 1886 and 1893', 'Oneida (Arimo), Idaho'], ['Wyoming', 'Mallery 1893'], ['Illinois', 'Mallery 1893'], ['Alaska', 'Emmons 1908'], ['Nebraska', 'Mallery 1893'], ['Minnesota', 'Mallery 1893'], ['Maryland', 'Mallery 1893'], ['Tazewell', 'Mallery 1893', 'Virginia'],
    ['West Virginia', 'Mallery 1893'], ['Roberts County', 'Mallery 1893', 'South Dakota'], ['Forsyth County', 'Mallery 1893', 'Georgia'], ['North Carolina', 'Mallery 1893'], ['New York', 'Mallery 1893']]]
];
