// Static port reference points for display only.
export const hayPoint = {
  id: 'hay-point',
  name: 'Hay Point, Australia',
  // Maritime Safety Queensland's port channel boundary near the terminals.
  latitude: -21.242177,
  longitude: 149.301382,
  sourceName: 'Maritime Safety Queensland, Port of Hay Point, section 4.3',
  source: 'https://www.publications.qld.gov.au/ckan-publications-attachments-prod/resources/9aae3caf-1e13-4809-8955-42926bc278c2/hay-point_ppm_master_hay-point_july_2026.pdf#page=28',
}

export const mapPorts = [
  hayPoint,
  {
    id: 'paradip',
    name: 'Paradip Port',
    latitude: 20.266286,
    longitude: 86.674261,
    sourceName: 'Paradip Port Authority',
    source: 'https://paradipport.gov.in/know-your-port/',
  },
  {
    id: 'haldia',
    name: 'Haldia Port',
    latitude: 22.033333,
    longitude: 88.100000,
    sourceName: 'Syama Prasad Mookerjee Port, Haldia Dock Complex',
    source: 'https://smportkolkata.shipping.gov.in/smpk/hld/wp-content/uploads/sites/3/2026/05/Tender.pdf#page=28',
  },
  {
    id: 'dhamra',
    name: 'Dhamra Port',
    latitude: 20.828458,
    longitude: 86.964225,
    sourceName: 'Odisha Commerce & Transport Department',
    source: 'https://ct.odisha.gov.in/sites/default/files/2026-02/Annual%20Activities%20Report%282024-25%29%20.pdf#page=7',
  },
  {
    id: 'visakhapatnam',
    name: 'Visakhapatnam Port',
    latitude: 17.683333,
    longitude: 83.283333,
    sourceName: 'Visakhapatnam Port Authority, Vital Port Statistics',
    source: 'https://shipmin.gov.in/sites/default/files/VPA%20Report%20%28English%29.pdf#page=45',
  },
]

export function findMapPort(value?: string | null) {
  const name = value?.trim().toLowerCase()
  const id = name?.replace(/^synthetic-/, '').replace(/ port$/, '').replaceAll(' ', '-')
  return mapPorts.find(port => port.id === id || port.name.toLowerCase() === name)
}

