// SAMPLE DATA. Every name, date and number below is made up to show the layout of the officials
// page, which labels it "Sample data". Only sample mode and tests read it.
import type { OfficialsBlock } from '../../lib/elections/types'

export const OFFICIALS_STUB: OfficialsBlock = {
  stub: true,
  as_of: '2026-12-05',
  officials: [
    {
      body: 'City Council',
      seat: 'Ward 1',
      holder: 'Councilor A',
      term_ends: '2027-03',
      how: 'elected',
      race: { date: '2025-03-11', office: 'Ward 1 Councilor', margin: null, uncontested: true },
    },
    {
      body: 'City Council',
      seat: 'Ward 3',
      holder: 'Councilor D',
      term_ends: '2026-03',
      how: 'elected',
      race: { date: '2024-03-12', office: 'Ward 3 Councilor', margin: 12, uncontested: false },
    },
    {
      body: 'City Council',
      seat: 'Ward 2',
      holder: 'Councilor B',
      term_ends: '2028-03',
      how: 'elected',
      race: { date: '2026-03-10', office: 'Ward 2 Councilor', margin: 158, uncontested: false },
    },
    {
      body: 'City Council',
      seat: 'At-large',
      holder: 'Councilor C',
      term_ends: '2028-03',
      how: 'elected',
      race: { date: '2026-03-10', office: 'Councilor At-Large', margin: 21, uncontested: false },
    },
    {
      body: 'City Council',
      seat: 'At-large',
      holder: null,
      term_ends: '2028-03',
      how: 'write-in',
      race: null,
    },
    {
      body: 'School Board',
      seat: 'Seat 1',
      holder: 'Board Member A',
      term_ends: '2029-03',
      how: 'elected',
      race: { date: '2026-03-10', office: 'School Board', margin: 40, uncontested: false },
    },
    {
      body: 'Library Board of Trustees',
      seat: 'Trustee',
      holder: 'Trustee A',
      term_ends: '2029-03',
      how: 'elected',
      race: {
        date: '2026-03-10',
        office: 'Library Board of Trustees',
        margin: 40,
        uncontested: false,
      },
    },
    {
      body: 'Ward officers',
      seat: 'Ward 2 Moderator',
      holder: 'Moderator A',
      term_ends: '2028-03',
      how: 'elected',
      race: {
        date: '2026-03-10',
        office: 'Ward 2 Ward Moderator',
        margin: null,
        uncontested: true,
      },
    },
    {
      body: 'Ward officers',
      seat: 'Ward 3 Supervisor of the Checklist',
      holder: 'Supervisor A',
      term_ends: '2028-03',
      how: 'elected',
      race: {
        date: '2026-03-10',
        office: 'Ward 3 Sup. of Checklist',
        margin: null,
        uncontested: true,
      },
      note: "Elected in 2026 to refill one seat. The clerk's results don't say whose.",
    },
  ],
}
