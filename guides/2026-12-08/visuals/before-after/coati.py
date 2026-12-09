def coati(mood):
    stressed = mood == "stressed"
    fur, dark, light, snout = "#8B5A33", "#3E2717", "#F3E6D3", "#A06E45"
    eyes = ('<circle cx="127" cy="113" r="7" fill="#1c1410"/><circle cx="173" cy="113" r="7" fill="#1c1410"/>'
            '<circle cx="129" cy="111" r="2.2" fill="#fff"/><circle cx="175" cy="111" r="2.2" fill="#fff"/>'
            '<path d="M117 124 q10 5 20 0 M163 124 q10 5 20 0" stroke="#2a1a10" stroke-width="2.5" fill="none" opacity=".55"/>') if stressed else \
           ('<path d="M118 114 q9 -9 18 0 M164 114 q9 -9 18 0" stroke="#1c1410" stroke-width="4.5" fill="none" stroke-linecap="round"/>')
    brows = ('<ellipse cx="124" cy="92" rx="12" ry="5" fill="%s" transform="rotate(-18 124 92)"/>'
             '<ellipse cx="176" cy="92" rx="12" ry="5" fill="%s" transform="rotate(18 176 92)"/>' % (light, light)) if stressed else \
            ('<ellipse cx="125" cy="94" rx="12" ry="5" fill="%s"/><ellipse cx="175" cy="94" rx="12" ry="5" fill="%s"/>' % (light, light))
    mouth = '<path d="M138 206 q6 -5 12 0 q6 5 12 0" stroke="#2a1a10" stroke-width="3" fill="none" stroke-linecap="round"/>' if stressed else \
            '<path d="M137 203 q13 11 26 0" stroke="#2a1a10" stroke-width="3.5" fill="none" stroke-linecap="round"/>'
    extra = ('<path d="M214 70 q8 14 0 20 q-8 -6 0 -20z" fill="#7FB3D9"/><path d="M232 98 q6 10 0 15 q-6 -5 0 -15z" fill="#7FB3D9"/>'
             '<path d="M70 60 l8 -14 M84 66 l14 -8 M66 78 l-14 -4" stroke="#B5462A" stroke-width="4" stroke-linecap="round"/>') if stressed else \
            ('<g transform="translate(200 230)"><rect x="0" y="0" width="46" height="52" rx="7" fill="#F6EFE4" stroke="#3E2717" stroke-width="3"/>'
             '<path d="M46 12 q18 0 18 14 q0 14 -18 14" stroke="#3E2717" stroke-width="3" fill="none"/>'
             '<path d="M12 -8 q6 -10 0 -18 M26 -8 q6 -10 0 -18" stroke="#A2834F" stroke-width="3" fill="none" stroke-linecap="round"/>'
             '<rect x="0" y="16" width="46" height="9" fill="#AD4A0B"/></g>')
    return f'''<svg viewBox="0 0 300 300" xmlns="http://www.w3.org/2000/svg">
  <path d="M215 285 C 290 250, 300 150, 262 70" stroke="{fur}" stroke-width="30" fill="none" stroke-linecap="round"/>
  <path d="M215 285 C 290 250, 300 150, 262 70" stroke="{dark}" stroke-width="30" fill="none" stroke-dasharray="16 18"/>
  <path d="M78 300 C 80 230, 100 192, 150 190 C 200 192, 220 230, 222 300 Z" fill="#7A4B2B"/>
  <path d="M118 300 C 120 250, 132 222, 150 220 C 168 222, 180 250, 182 300 Z" fill="#C9A47E"/>
  <circle cx="104" cy="70" r="19" fill="{fur}"/><circle cx="104" cy="70" r="10" fill="{dark}"/>
  <circle cx="196" cy="70" r="19" fill="{fur}"/><circle cx="196" cy="70" r="10" fill="{dark}"/>
  <ellipse cx="150" cy="112" rx="56" ry="50" fill="{fur}"/>
  <ellipse cx="150" cy="114" rx="47" ry="19" fill="{dark}"/>
  {brows}
  <ellipse cx="127" cy="131" rx="11" ry="6" fill="{light}"/><ellipse cx="173" cy="131" rx="11" ry="6" fill="{light}"/>
  <path d="M120 128 C 124 160, 136 184, 150 190 C 164 184, 176 160, 180 128 C 168 136, 132 136, 120 128 Z" fill="{snout}"/>
  <path d="M136 140 C 140 160, 145 174, 150 180 C 155 174, 160 160, 164 140 C 156 145, 144 145, 136 140 Z" fill="#C08A5C"/>
  <ellipse cx="150" cy="188" rx="13" ry="9" fill="#1c1410"/><ellipse cx="146" cy="185" rx="4" ry="2.5" fill="#5a4636"/>
  {eyes}
  {mouth}
  {extra}
</svg>'''
