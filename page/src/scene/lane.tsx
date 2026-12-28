// The lane of the chai stall, seen from across the street. 1200 wide, the ground at 760, everything drawn here in code.
import { memo, type ReactNode } from 'react'

const OUTLINE =
  'M-1400 760V350H-900V270H-560V330H-300V200H-60V260H22V150H214V296H862V300H872V760H926V372H1210V300H1480V230' +
  'H1800V330H2200V260H2600V1300H-1400Z'
const NIGHT = '#0a0f2c'

const times = (n: number, draw: (i: number) => ReactNode): ReactNode[] =>
  Array.from({ length: n }, (_, i) => <g key={i}>{draw(i)}</g>)

/** The neighbours to the left and right, only seen in very wide windows. */
const NEIGHBOURS = (
  <g>
    <path d="M-1400 760V350H-900V270H-560V330H-300V200H-60V260H22V760Z" fill="#54506a" />
    <path d="M-60 260H22V760H-60Z" fill="#474460" />
    <path d="M1210 760V300H1480V230H1800V330H2200V260H2600V760Z" fill="#575069" />
    <g fill="#3a3753">
      {times(14, (i) => (
        <>
          <rect x={-1330 + i * 92} y="400" width="42" height="66" />
          <rect x={-1330 + i * 92} y="540" width="42" height="66" />
          <rect x={1250 + i * 92} y="410" width="42" height="66" />
          <rect x={1250 + i * 92} y="560" width="42" height="66" />
        </>
      ))}
    </g>
  </g>
)

const CHAMBERS = (
  <g>
    <path d="M22 150H214V760H22Z" fill="#7d8479" />
    <path d="M182 150H214V760H182Z" fill="#666d66" />
    <path d="M14 142H220V160H14Z" fill="#8f968a" />
    <path d="M176 142V84M164 96H190M168 106H186" stroke="#5a5f5c" strokeWidth="3" fill="none" />
    {times(3, (floor) => (
      <>
        <path d={`M22 ${318 + floor * 128}H214V${326 + floor * 128}H22Z`} fill="#69705f" opacity=".8" />
        {times(3, (i) => (
          <rect x={36 + i * 52} y={214 + floor * 128} width="42" height="84" fill="#39424a" />
        ))}
        <path
          d={`M36 ${256 + floor * 128}H78M88 ${256 + floor * 128}H130M140 ${256 + floor * 128}H182`}
          stroke="#59625f"
          strokeWidth="2"
        />
      </>
    ))}
    <path d="M146 296q-6 20 2 44t-3 60" stroke="#575d55" strokeWidth="2.500" fill="none" opacity=".7" />
    <path d="M36 298h42v5H36zM140 426h42v5h-42z" fill="#8f968a" />
    <path d="M22 590H214V760H22Z" fill="#5f6660" />
    <rect x="30" y="596" width="176" height="27" rx="2" fill="#39433f" />
    <text x="118" y="615" textAnchor="middle" className="sign" fontSize="16.500" fill="#d8cda6" textLength="160">
      SUNRISE CHAMBERS
    </text>
  </g>
)
/** The door of the offices. A light burns in there at any hour, and the lift has never come. */
const HALL = (
  <g>
    <rect x="70" y="636" width="96" height="124" fill="#8a7f63" />
    <path d="M70 636H166V648H70Z" fill="#6b624e" />
    <rect x="118" y="660" width="38" height="100" fill="#5d6a72" />
    <path d="M137 660V760" stroke="#434d55" strokeWidth="2" />
    <g transform="rotate(-4 137 692)">
      <rect x="121" y="680" width="33" height="24" fill="#f1ead6" />
      <path d="M126 687h23M129 692h17M127 697h21" stroke="#8c3a33" strokeWidth="2" />
    </g>
    <path d="M78 760V748H92V736H106V724H114" stroke="#5a5240" strokeWidth="4" fill="none" />
    <path d="M70 636H166V760" stroke="#4b4637" strokeWidth="3" fill="none" />
    <path d="M58 760H178V766H58Z" fill="#a39c86" />
  </g>
)

const slats = (x: number, y: number, high: number) =>
  Array.from({ length: Math.floor((high - 4) / 8) }, (_, i) => `M${x} ${y + i * 8}h16`).join('')

const shutters = (x: number, y: number, wide: number, high: number, color: string) => (
  <g fill={color}>
    <path d={`M${x - 24} ${y - 2}h22v${high + 4}h-22zM${x + wide + 2} ${y - 2}h22v${high + 4}h-22z`} />
    <path
      d={[x - 21, x + wide + 5].map((side) => slats(side, y + 6, high)).join('')}
      stroke="#0d2a30"
      strokeOpacity=".28"
      strokeWidth="2"
    />
  </g>
)

/** Everybody's own window. The third is above the stall, the last is the hut on the roof. */
export const WINDOWS = [
  { x: 266, y: 352, wide: 62, high: 92 },
  { x: 398, y: 352, wide: 62, high: 92 },
  { x: 542, y: 346, wide: 96, high: 100 },
  { x: 730, y: 352, wide: 62, high: 92 },
  { x: 352, y: 238, wide: 46, high: 50 },
]
const HOUSE = (
  <g>
    <path d="M318 296V226H436V296Z" fill="#7c7f8c" />
    <path d="M308 228L322 212H446L440 228Z" fill="#5f6373" />
    {times(9, (i) => (
      <path d={`M${322 + i * 13} 214L${318 + i * 14} 227`} stroke="#767b8b" strokeWidth="2" />
    ))}
    <path d="M410 296V244H430V296Z" fill="#3e4152" />
    <rect x="640" y="236" width="86" height="52" rx="8" fill="#3b4153" />
    <path d="M648 288V298M718 288V298M640 252H726M640 270H726" stroke="#2c3142" strokeWidth="4" />
    <path d="M520 296V214M496 224L544 218M502 238L538 233" stroke="#4a4656" strokeWidth="3" />
    <path d="M214 296H862V760H214Z" fill="#b08457" />
    <path d="M214 296H862V312H214Z" fill="#c99a68" />
    <path d="M214 484H862V500H214Z" fill="#8f6741" />
    <path d="M836 312H862V760H836Z" fill="#8f6741" opacity=".55" />
    <path
      d="M470 312q-8 30 4 52t-6 70M690 330q10 16 2 36M236 420q12 14 2 40"
      stroke="#98704a"
      strokeWidth="2.500"
      fill="none"
    />
    <path d="M660 316h30v18h-22zM222 330h24v26h-16z" fill="#c4976a" opacity=".7" />
    {WINDOWS.slice(0, 4).map((w, i) => (
      <g key={i}>
        {shutters(w.x, w.y, w.wide, w.high, '#3f8a86')}
        <rect x={w.x - 4} y={w.y - 5} width={w.wide + 8} height={w.high + 10} fill="#6d4a31" />
        <path d={`M${w.x - 12} ${w.y + w.high + 4}h${w.wide + 24}v7h-${w.wide + 24}z`} fill="#d2a878" />
      </g>
    ))}
    <rect x="348" y="234" width="54" height="58" fill="#4d5060" />
  </g>
)
const LAUNDRY = (
  <g>
    <path d="M656 380Q676 392 704 382" stroke="#4d4152" strokeWidth="1.600" fill="none" />
    <path d="M664 384h15l2 30h-17z" fill="#d9c7a0" />
    <path d="M684 388h14l-1 24h-12z" fill="#6f7fae" />
  </g>
)

const SHOP = (
  <g>
    <rect x="236" y="540" width="190" height="220" fill="#54303f" />
    <path d="M236 540H426V566H236Z" fill="#3f2431" />
    <path d="M250 584H412" stroke="#c7a77d" strokeWidth="2.500" />
    {[
      ['#c9566f', 256],
      ['#e0a23e', 277],
      ['#5d8f86', 298],
      ['#a04c86', 319],
      ['#d97b4a', 340],
      ['#6a78b4', 361],
      ['#c7b06a', 382],
    ].map(([color, x]) => (
      <path key={x} d={`M${x} 588l9 -5l9 5l4 9l-6 3v24h-14v-24l-6 -3z`} fill={String(color)} />
    ))}
    <path
      d="M250 640c-3 -14 1 -24 7 -26c6 2 10 12 7 26l3 22h-20zM257 662V744M246 746h22"
      fill="#c9a98a"
      stroke="#8b6f55"
      strokeWidth="1.500"
    />
    <path d="M236 540V760M426 540V760" stroke="#35202a" strokeWidth="5" />
  </g>
)
const SEWING = (
  <g>
    <path
      d="M338 712H424V718H338ZM346 718L340 764M416 718L422 764M350 742H414"
      fill="#6b4630"
      stroke="#4d3222"
      strokeWidth="4"
    />
    <path d="M352 712V702H410V712Z" fill="#1f1d26" />
    <path
      d="M356 702C354 682 362 676 374 676H402C410 676 410 690 406 702H396V688H372C366 690 366 696 366 702Z"
      fill="#26242e"
    />
    <circle cx="411" cy="690" r="9" fill="none" stroke="#8b8f9c" strokeWidth="2.500" />
    <path d="M374 682h20" stroke="#e0b65e" strokeWidth="1.500" />
    <path d="M338 712c-8 4 -12 20 -8 36c8 2 14 0 18 -4V712z" fill="#c9566f" />
  </g>
)

const STALL_BACK = (
  <g>
    <rect x="444" y="556" width="396" height="204" fill="#7b4a2b" />
    <rect x="444" y="556" width="396" height="204" fill="url(#stove-light)" />
    <path d="M476 612H646M476 652H646" stroke="#4a2c1a" strokeWidth="6" />
    {[
      ['#d8a24a', 482],
      ['#b5573a', 506],
      ['#8fae72', 530],
      ['#e6cf9a', 554],
      ['#a8663f', 578],
      ['#d8a24a', 602],
      ['#7f98b8', 624],
    ].map(([color, x]) => (
      <g key={x}>
        <rect x={Number(x)} y="588" width="17" height="21" rx="3" fill={String(color)} />
        <rect x={Number(x) + 2} y="583" width="13" height="5" rx="1" fill="#c4c8d2" />
      </g>
    ))}
    {times(7, (i) => (
      <path d={`M${484 + i * 15} 636h10l-1.500 13h-7z`} fill="#dcbf94" opacity=".85" />
    ))}
    <path d="M600 630h36v19h-36z" fill="#d9b768" />
    <path d="M604 634h28M604 639h22" stroke="#a5482f" strokeWidth="2" />
    <rect x="692" y="580" width="86" height="78" fill="#5b3a22" />
    <rect x="697" y="585" width="76" height="68" fill="#22332f" />
    <g className="hand" fontSize="13.500" fill="#eee7d4">
      <text x="702" y="602">
        chai
      </text>
      <text x="768" y="602" textAnchor="end">
        10
      </text>
      <text x="702" y="619" fontSize="12.500">
        vada pav
      </text>
      <text x="768" y="619" textAnchor="end">
        20
      </text>
      <text x="735" y="641" fontSize="10.500" textAnchor="middle" fill="#f3b06a">
        credit: tomorrow
      </text>
    </g>
    <path d="M800 604c0 -16 22 -16 22 0v26h-22z" fill="#c4932f" opacity=".9" />
    <circle cx="811" cy="604" r="5" fill="#7a2f2a" />
  </g>
)
const counter = (awake: boolean) => (
  <g>
    <path d="M484 690H626V700H484Z" fill="#c98f58" />
    <path d="M489 700H621V762H489Z" fill="#8c3f33" />
    <path d="M489 700H621V712H489Z" fill="#6f2f27" />
    <path d="M500 720h26v30h-26zM534 720h26v30h-26zM568 720h26v30h-26z" fill="#a14b3b" />
    <path d="M596 720h20v30h-20z" fill="#a14b3b" />
    <path d="M494 690v-14h34v14M500 676v14M511 676v14M522 676v14" stroke="#c5cad6" strokeWidth="1.600" fill="none" />
    {[497, 507, 517].map((x) => (
      <path key={x} d={`M${x} 676h8l-1 13h-6z`} fill="#d5803a" />
    ))}
    <path d="M566 690V680H616V690Z" fill="#2c2a35" />
    {awake && (
      <g className="flame">
        <path
          d="M576 681c-2 -6 4 -7 4 -12c4 4 5 8 3 12zM591 681c-2 -7 4 -8 4 -14c5 5 6 10 3 14zM606 681
              c-2 -5 3 -6 3 -10c4 3 4 7 2 10z"
          fill="#ff9d3c"
        />
      </g>
    )}
    <path d="M570 670c-3 -20 6 -28 22 -28s25 8 22 28z" fill="#a9aebc" />
    <path d="M592 642c10 0 25 8 22 28h-14c4 -12 0 -22 -8 -28z" fill="#7d8293" />
    <path d="M578 656l5 4M600 650l-4 6" stroke="#7d8293" strokeWidth="2" />
    <path d="M570 662l-13 -9l-3 -9" stroke="#a9aebc" strokeWidth="6" fill="none" strokeLinecap="round" />
    <path d="M576 645C576 622 608 622 608 645" stroke="#3a3440" strokeWidth="4" fill="none" />
    <circle cx="592" cy="640" r="3.500" fill="#3a3440" />
  </g>
)
const STEAM = (
  <g className="steam" stroke="#fff3df" strokeWidth="5" fill="none" strokeLinecap="round">
    <path d="M553 636c-6 -10 6 -14 0 -26" />
    <path d="M596 630c-7 -11 7 -15 0 -29" />
    <path d="M612 634c-5 -9 6 -13 1 -23" />
  </g>
)
const STOOL = (
  <g>
    <path d="M640 720h34v7h-34z" fill="#3f9a5e" />
    <path d="M645 727l-4 36M669 727l4 36M643 746h28" stroke="#2f7a49" strokeWidth="4" strokeLinecap="round" />
  </g>
)
const bench = (x: number, wide: number) => (
  <g>
    <path d={`M${x} 736h${wide}v8h-${wide}z`} fill="#8a5a35" />
    <path d={`M${x} 744h${wide}v3h-${wide}z`} fill="#5e3d24" />
    <path
      d={`M${x + 8} 747L${x + 5} 782M${x + wide - 8} 747L${x + wide - 5} 782`}
      stroke="#5e3d24"
      strokeWidth="6"
      strokeLinecap="round"
    />
  </g>
)
/** Nobody owns up to it. */
const UMBRELLA = (
  <g transform="translate(-8 -2) rotate(15 436 782) translate(-109 -195) scale(1.250)">
    <path d="M436 786L436 690" stroke="#8b1f26" strokeWidth="3" />
    <path d="M436 780C426 760 425 730 434 700H438C447 730 446 760 436 780Z" fill="#e3262e" />
    <path d="M436 780C441 760 442 730 438 700H436Z" fill="#a9151e" />
    <path d="M430 742q6 4 13 0" stroke="#a9151e" strokeWidth="2" fill="none" />
    <path
      d="M436 692V678Q436 670 444 671Q450 673 448 680"
      stroke="#5a3a22"
      strokeWidth="4"
      fill="none"
      strokeLinecap="round"
    />
  </g>
)
const ROOF = (
  <g>
    <path d="M428 512H852L868 552H414Z" fill="#6c7689" />
    <path d="M414 552H868V560H414Z" fill="#4d5567" />
    {times(27, (i) => (
      <path d={`M${438 + i * 15.7} 513L${427 + i * 16.5} 551`} stroke="#566074" strokeWidth="3" />
    ))}
    <path d="M560 514l30 0l6 37h-34z" fill="#8a6a58" opacity=".5" />
    <g transform="translate(760 512)">
      <path d="M-20 0C-24 -14 -8 -20 4 -16C10 -24 22 -22 22 -12C24 -4 18 0 14 0Z" fill="#2b2733" />
      <path d="M9 -20l2 -8l6 6M17 -21l5 -6l2 8" fill="#2b2733" />
      <path
        className="tail"
        d="M-19 -3q-14 2 -14 12"
        stroke="#2b2733"
        strokeWidth="5"
        fill="none"
        strokeLinecap="round"
      />
      <path d="M12 -13h3M18 -13h2" stroke="#d9c35a" strokeWidth="1.500" />
    </g>
  </g>
)

const SCOOTER = (
  <g transform="translate(1036 784)">
    <circle cx="-34" cy="-13" r="14" fill="#1b1a26" />
    <circle cx="42" cy="-13" r="14" fill="#1b1a26" />
    <circle cx="-34" cy="-13" r="6" fill="#9aa3b8" />
    <circle cx="42" cy="-13" r="6" fill="#9aa3b8" />
    <path
      d="M-54 -26C-54 -46 -26 -48 -14 -38L-8 -20H20C26 -44 28 -60 26 -70L34 -72C40 -56 44 -40 52 -28
          C44 -34 34 -30 28 -14H-16C-18 -30 -40 -34 -54 -26Z"
      fill="#3479c4"
    />
    <path d="M-54 -26C-54 -46 -26 -48 -14 -38L-12 -31C-26 -40 -46 -38 -54 -26Z" fill="#5d9ddf" />
    <path d="M-46 -46Q-28 -56 -8 -46L-10 -40Q-28 -46 -44 -40Z" fill="#2a2431" />
    <path d="M20 -76L38 -80M28 -78L28 -70" stroke="#2a2431" strokeWidth="4" strokeLinecap="round" />
    <circle cx="37" cy="-66" r="5" fill="#ffe2a6" />
    <g transform="rotate(5 4 -34)">
      <path d="M-6 -60L4 -48L14 -60" stroke="#5c4631" fill="none" />
      <rect x="-13" y="-48" width="36" height="22" fill="#efe5cf" />
      <text x="5" y="-34" textAnchor="middle" className="hand" fontSize="12.500" fill="#3a2416">
        for sale
      </text>
    </g>
  </g>
)
const RIGHT_HOUSE = (
  <g>
    <path d="M926 372H1210V760H926Z" fill="#5f7d80" />
    <path d="M926 372H1210V386H926Z" fill="#799799" />
    <path d="M926 540H1210V552H926Z" fill="#4a6569" />
    <path d="M1186 386H1210V760H1186Z" fill="#4a6569" opacity=".6" />
    {[962, 1082].map((x) => (
      <g key={x}>
        <rect x={x} y="418" width="64" height="86" fill="#2f4248" />
        <path d={`M${x + 32} 418v86M${x} 460h64`} stroke="#54706f" strokeWidth="3" />
        <path d={`M${x - 8} 504h80v7h-80z`} fill="#8ca9a8" />
      </g>
    ))}
    <g>
      <rect x="966" y="490" width="20" height="15" rx="2" fill="#a05a3c" />
      <path d="M976 490c-10 -8 -8 -20 -2 -24c0 8 2 10 2 14c2 -8 8 -12 12 -10c0 8 -4 16 -12 20z" fill="#6f9a5a" />
    </g>
    <rect x="950" y="590" width="150" height="170" fill="#7c8696" />
    {times(12, (i) => (
      <path d={`M950 ${602 + i * 14}H1100`} stroke="#667082" strokeWidth="3" />
    ))}
    <rect x="944" y="560" width="162" height="31" rx="2" fill="#8c3f33" />
    <text x="1025" y="582" textAnchor="middle" className="sign" fontSize="20" fill="#f3d9a4">
      PAAN
    </text>
    <path d="M1120 640h66v120h-66z" fill="#39525a" />
    <rect x="1126" y="600" width="50" height="28" fill="#d9c7a0" opacity=".6" />
    <path d="M1131 607h38M1131 613h30M1131 619h34" stroke="#6b5f4a" strokeWidth="2" opacity=".7" />
  </g>
)
const GAP = (
  <g>
    <path d="M862 760V400L872 330H926V760Z" fill="#241f3f" opacity=".55" />
    <path d="M872 760L886 560H906L926 760Z" fill="#6a4a52" opacity=".55" />
    <path d="M886 560H906V520H886Z" fill="#ffb868" opacity=".5" />
    <circle cx="896" cy="548" r="3" fill="#ffd9a0" />
  </g>
)
const STREET = (
  <g>
    <path d="M-1400 760H2600V788H-1400Z" fill="#7d7470" />
    <path d="M-1400 784H2600V792H-1400Z" fill="#5a5358" />
    <path d="M-1400 792H2600V1300H-1400Z" fill="#4a4654" />
    {times(34, (i) => (
      <path d={`M${-1380 + i * 118} 760l-6 24`} stroke="#6a6263" strokeWidth="2" />
    ))}
    <path
      d="M-200 846h90M60 866h60M330 838h44M520 872h110M760 846h50M930 872h80M1140 842h60M1400 860h100"
      stroke="#5a5666"
      strokeWidth="3"
      strokeLinecap="round"
    />
    <path d="M700 812q24 -6 48 0t52 2" stroke="#3a3645" strokeWidth="2" fill="none" />
    <ellipse cx="250" cy="852" rx="44" ry="7" fill="#3c3a4e" />
  </g>
)
const WIRES = (
  <g stroke="#1a1730" strokeWidth="1.800" fill="none" opacity=".85">
    <path d="M214 176Q560 330 926 384M214 190Q640 262 1210 330M118 142Q-100 210 -300 210" />
    <g transform="translate(604 262)">
      <path d="M-12 -4C-8 -14 6 -16 10 -10L18 -9L11 -6C10 0 0 4 -6 1L-20 6Z" fill="#14121f" stroke="none" />
      <path d="M-2 1V6M3 1V6" strokeWidth="1.500" />
    </g>
  </g>
)

/** Everything the light of the hour falls on, and then the dark on top of it. */
export const Houses = memo(function Houses({ dark, shop }: { dark: number; shop: boolean }) {
  return (
    <g>
      {NEIGHBOURS}
      {GAP}
      {CHAMBERS}
      {RIGHT_HOUSE}
      {HOUSE}
      <g transform="rotate(-2 331 520)">
        <rect x="283" y="505" width="96" height="28" fill="#c3a06a" />
        <path d="M291 505V497M371 505V497" stroke="#5c4631" strokeWidth="1.500" />
        <text x="331" y="525" textAnchor="middle" className="hand" fontSize="19" fill="#3a2416">
          {shop ? 'tailor, open' : 'tailor, closed'}
        </text>
      </g>
      {LAUNDRY}
      {STREET}
      <path d={OUTLINE} fill={NIGHT} opacity={dark} />
      {WIRES}
    </g>
  )
})

const BULBS = Array.from({ length: 13 }, (_, i) => ({
  x: 436 + i * 34,
  y: 566 + Math.sin((i / 12) * Math.PI * 3) ** 2 * 8,
}))

/** The stall and the shop have light of their own. `open`: the shutter is up. */
export const Lit = memo(function Lit({
  lamps,
  open,
  shop,
  quiet,
}: {
  lamps: number
  open: boolean
  shop: boolean
  quiet: boolean
}) {
  return (
    <g>
      <defs>
        <radialGradient id="stove-light" cx=".38" cy=".5" r=".75">
          <stop offset="0" stopColor="#ffc271" stopOpacity=".75" />
          <stop offset=".6" stopColor="#ef8d3f" stopOpacity=".3" />
          <stop offset="1" stopColor="#3a1c1c" stopOpacity=".5" />
        </radialGradient>
        <radialGradient id="warm">
          <stop offset="0" stopColor="#ffb45e" stopOpacity=".55" />
          <stop offset="1" stopColor="#ff9440" stopOpacity="0" />
        </radialGradient>
        <linearGradient id="cone" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#ffd9a0" stopOpacity=".5" />
          <stop offset="1" stopColor="#ffb868" stopOpacity="0" />
        </linearGradient>
        <clipPath id="stall-front">
          <rect x="444" y="556" width="396" height="206" />
        </clipPath>
        {WINDOWS.map((w, i) => (
          <clipPath key={i} id={`window-${i}`}>
            <rect x={w.x} y={w.y} width={w.wide} height={w.high} />
          </clipPath>
        ))}
      </defs>
      {HALL}
      {SHOP}
      {!shop && <rect x="236" y="540" width="190" height="220" fill={NIGHT} opacity={0.12 + lamps * 0.42} />}
      {STALL_BACK}
      {quiet && open && <rect x="444" y="556" width="396" height="204" fill={NIGHT} opacity={0.2 + lamps * 0.4} />}
    </g>
  )
})

export const Counter = memo(function Counter({ awake }: { awake: boolean }) {
  return (
    <g>
      {counter(awake)}
      {awake && STEAM}
      {STOOL}
    </g>
  )
})

export const Front = memo(function Front({
  open,
  lamps,
  shop,
  quiet,
}: {
  open: boolean
  lamps: number
  shop: boolean
  quiet: boolean
}) {
  const burns = (i: number) => open && (!quiet || lamps < 0.05 || i === 6)
  return (
    <g>
      {SEWING}
      {!shop && <path d="M330 670H426V766H330Z" fill={NIGHT} opacity={lamps * 0.38} />}
      <g clipPath="url(#stall-front)">
        <g className={open ? 'shutter shutter-up' : 'shutter'}>
          <rect x="444" y="552" width="396" height="210" fill="#59647a" />
          {times(15, (i) => (
            <path d={`M444 ${566 + i * 14}H840`} stroke="#465067" strokeWidth="4" />
          ))}
          <g transform="translate(-84 -26) rotate(-2 642 659)" className="hand">
            <rect x="566" y="628" width="152" height="62" fill="#e3d5b4" />
            <text x="642" y="655" textAnchor="middle" fontSize="20" fill="#3a2416">
              back at a
            </text>
            <text x="642" y="678" textAnchor="middle" fontSize="20" fill="#3a2416">
              quarter to six
            </text>
          </g>
        </g>
      </g>
      {ROOF}
      {bench(440, 84)}
      {bench(724, 118)}
      {UMBRELLA}
      <g className="bulbs">
        <path
          d={`M424 558${BULBS.map(({ x, y }) => `L${x} ${y - 4}`).join('')}L860 558`}
          stroke="#2a2431"
          strokeWidth="1.500"
          fill="none"
        />
        {BULBS.map(({ x, y }, i) => (
          <g key={i}>
            {burns(i) && <circle cx={x} cy={y + 2} r={quiet ? 34 : 13} fill="url(#warm)" />}
            <circle cx={x} cy={y + 2} r="3.600" fill={burns(i) ? '#ffe0a3' : '#6b6478'} />
          </g>
        ))}
      </g>
      <g>
        <path d="M886 776L892 470Q894 450 914 452" stroke="#2c2a3c" strokeWidth="7" fill="none" strokeLinecap="round" />
        <path d="M876 776H898V784H876Z" fill="#2c2a3c" />
        <path d="M906 452H942L934 468H914Z" fill="#3b394e" />
        <path d="M914 468H934L990 790H858Z" fill="url(#cone)" opacity={lamps * 0.75} />
        <ellipse cx="924" cy="796" rx="110" ry="22" fill="url(#warm)" opacity={lamps * 0.9} />
        <path d="M914 468H934Q924 478 914 468Z" fill="#ffe7b8" opacity={0.25 + lamps * 0.75} />
      </g>
      {SCOOTER}
      <path d="M966 684H1106V800H966Z" fill={NIGHT} opacity="0" />
    </g>
  )
})

/** The light that falls out of the stall onto the lane, over everybody who stands there. */
export const Glow = memo(function Glow({ open, lamps }: { open: boolean; lamps: number }) {
  if (!open) return null
  return (
    <g opacity={0.35 + lamps * 0.65} pointerEvents="none">
      <ellipse cx="600" cy="690" rx="330" ry="180" fill="url(#warm)" opacity=".5" />
      <ellipse cx="620" cy="800" rx="390" ry="60" fill="url(#warm)" opacity=".7" />
    </g>
  )
})
