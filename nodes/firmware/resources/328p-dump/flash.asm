
flash.bin:     file format binary


Disassembly of section .data:

00000000 <.data>:
       0:	0c 94 5c 00 	jmp	0xb8	;  0xb8
       4:	0c 94 79 00 	jmp	0xf2	;  0xf2
       8:	0c 94 79 00 	jmp	0xf2	;  0xf2
       c:	0c 94 79 00 	jmp	0xf2	;  0xf2
      10:	0c 94 79 00 	jmp	0xf2	;  0xf2
      14:	0c 94 79 00 	jmp	0xf2	;  0xf2
      18:	0c 94 79 00 	jmp	0xf2	;  0xf2
      1c:	0c 94 79 00 	jmp	0xf2	;  0xf2
      20:	0c 94 79 00 	jmp	0xf2	;  0xf2
      24:	0c 94 79 00 	jmp	0xf2	;  0xf2
      28:	0c 94 79 00 	jmp	0xf2	;  0xf2
      2c:	0c 94 79 00 	jmp	0xf2	;  0xf2
      30:	0c 94 79 00 	jmp	0xf2	;  0xf2
      34:	0c 94 79 00 	jmp	0xf2	;  0xf2
      38:	0c 94 79 00 	jmp	0xf2	;  0xf2
      3c:	0c 94 79 00 	jmp	0xf2	;  0xf2
      40:	0c 94 0b 01 	jmp	0x216	;  0x216
      44:	0c 94 79 00 	jmp	0xf2	;  0xf2
      48:	0c 94 79 00 	jmp	0xf2	;  0xf2
      4c:	0c 94 79 00 	jmp	0xf2	;  0xf2
      50:	0c 94 79 00 	jmp	0xf2	;  0xf2
      54:	0c 94 79 00 	jmp	0xf2	;  0xf2
      58:	0c 94 79 00 	jmp	0xf2	;  0xf2
      5c:	0c 94 79 00 	jmp	0xf2	;  0xf2
      60:	0c 94 79 00 	jmp	0xf2	;  0xf2
      64:	0c 94 79 00 	jmp	0xf2	;  0xf2
      68:	00 00       	nop
      6a:	00 08       	sbc	r0, r0
      6c:	00 02       	muls	r16, r16
      6e:	01 00       	.word	0x0001	; ????
      70:	00 03       	mulsu	r16, r16
      72:	04 07       	cpc	r16, r20
	...
      80:	25 00       	.word	0x0025	; ????
      82:	28 00       	.word	0x0028	; ????
      84:	2b 00       	.word	0x002b	; ????
      86:	00 00       	nop
      88:	00 00       	nop
      8a:	24 00       	.word	0x0024	; ????
      8c:	27 00       	.word	0x0027	; ????
      8e:	2a 00       	.word	0x002a	; ????
      90:	04 04       	cpc	r0, r4
      92:	04 04       	cpc	r0, r4
      94:	04 04       	cpc	r0, r4
      96:	04 04       	cpc	r0, r4
      98:	02 02       	muls	r16, r18
      9a:	02 02       	muls	r16, r18
      9c:	02 02       	muls	r16, r18
      9e:	03 03       	mulsu	r16, r19
      a0:	03 03       	mulsu	r16, r19
      a2:	03 03       	mulsu	r16, r19
      a4:	01 02       	muls	r16, r17
      a6:	04 08       	sbc	r0, r4
      a8:	10 20       	and	r1, r0
      aa:	40 80       	ld	r4, Z
      ac:	01 02       	muls	r16, r17
      ae:	04 08       	sbc	r0, r4
      b0:	10 20       	and	r1, r0
      b2:	01 02       	muls	r16, r17
      b4:	04 08       	sbc	r0, r4
      b6:	10 20       	and	r1, r0
      b8:	11 24       	eor	r1, r1
      ba:	1f be       	out	0x3f, r1	; 63
      bc:	cf ef       	ldi	r28, 0xFF	; 255
      be:	d8 e0       	ldi	r29, 0x08	; 8
      c0:	de bf       	out	0x3e, r29	; 62
      c2:	cd bf       	out	0x3d, r28	; 61
      c4:	11 e0       	ldi	r17, 0x01	; 1
      c6:	a0 e0       	ldi	r26, 0x00	; 0
      c8:	b1 e0       	ldi	r27, 0x01	; 1
      ca:	e4 e1       	ldi	r30, 0x14	; 20
      cc:	f4 e0       	ldi	r31, 0x04	; 4
      ce:	02 c0       	rjmp	.+4      	;  0xd4
      d0:	05 90       	lpm	r0, Z+
      d2:	0d 92       	st	X+, r0
      d4:	a0 31       	cpi	r26, 0x10	; 16
      d6:	b1 07       	cpc	r27, r17
      d8:	d9 f7       	brne	.-10     	;  0xd0
      da:	21 e0       	ldi	r18, 0x01	; 1
      dc:	a0 e1       	ldi	r26, 0x10	; 16
      de:	b1 e0       	ldi	r27, 0x01	; 1
      e0:	01 c0       	rjmp	.+2      	;  0xe4
      e2:	1d 92       	st	X+, r1
      e4:	a9 31       	cpi	r26, 0x19	; 25
      e6:	b2 07       	cpc	r27, r18
      e8:	e1 f7       	brne	.-8      	;  0xe2
      ea:	0e 94 55 01 	call	0x2aa	;  0x2aa
      ee:	0c 94 08 02 	jmp	0x410	;  0x410
      f2:	0c 94 00 00 	jmp	0	;  0x0
      f6:	90 e0       	ldi	r25, 0x00	; 0
      f8:	fc 01       	movw	r30, r24
      fa:	ec 55       	subi	r30, 0x5C	; 92
      fc:	ff 4f       	sbci	r31, 0xFF	; 255
      fe:	24 91       	lpm	r18, Z
     100:	80 57       	subi	r24, 0x70	; 112
     102:	9f 4f       	sbci	r25, 0xFF	; 255
     104:	fc 01       	movw	r30, r24
     106:	84 91       	lpm	r24, Z
     108:	88 23       	and	r24, r24
     10a:	99 f0       	breq	.+38     	;  0x132
     10c:	90 e0       	ldi	r25, 0x00	; 0
     10e:	88 0f       	add	r24, r24
     110:	99 1f       	adc	r25, r25
     112:	fc 01       	movw	r30, r24
     114:	ea 57       	subi	r30, 0x7A	; 122
     116:	ff 4f       	sbci	r31, 0xFF	; 255
     118:	a5 91       	lpm	r26, Z+
     11a:	b4 91       	lpm	r27, Z
     11c:	fc 01       	movw	r30, r24
     11e:	e4 58       	subi	r30, 0x84	; 132
     120:	ff 4f       	sbci	r31, 0xFF	; 255
     122:	85 91       	lpm	r24, Z+
     124:	94 91       	lpm	r25, Z
     126:	8f b7       	in	r24, 0x3f	; 63
     128:	f8 94       	cli
     12a:	ec 91       	ld	r30, X
     12c:	e2 2b       	or	r30, r18
     12e:	ec 93       	st	X, r30
     130:	8f bf       	out	0x3f, r24	; 63
     132:	08 95       	ret
     134:	90 e0       	ldi	r25, 0x00	; 0
     136:	fc 01       	movw	r30, r24
     138:	e8 59       	subi	r30, 0x98	; 152
     13a:	ff 4f       	sbci	r31, 0xFF	; 255
     13c:	24 91       	lpm	r18, Z
     13e:	fc 01       	movw	r30, r24
     140:	ec 55       	subi	r30, 0x5C	; 92
     142:	ff 4f       	sbci	r31, 0xFF	; 255
     144:	34 91       	lpm	r19, Z
     146:	fc 01       	movw	r30, r24
     148:	e0 57       	subi	r30, 0x70	; 112
     14a:	ff 4f       	sbci	r31, 0xFF	; 255
     14c:	e4 91       	lpm	r30, Z
     14e:	ee 23       	and	r30, r30
     150:	c9 f0       	breq	.+50     	;  0x184
     152:	22 23       	and	r18, r18
     154:	39 f0       	breq	.+14     	;  0x164
     156:	23 30       	cpi	r18, 0x03	; 3
     158:	01 f1       	breq	.+64     	;  0x19a
     15a:	a8 f4       	brcc	.+42     	;  0x186
     15c:	21 30       	cpi	r18, 0x01	; 1
     15e:	19 f1       	breq	.+70     	;  0x1a6
     160:	22 30       	cpi	r18, 0x02	; 2
     162:	29 f1       	breq	.+74     	;  0x1ae
     164:	f0 e0       	ldi	r31, 0x00	; 0
     166:	ee 0f       	add	r30, r30
     168:	ff 1f       	adc	r31, r31
     16a:	e4 58       	subi	r30, 0x84	; 132
     16c:	ff 4f       	sbci	r31, 0xFF	; 255
     16e:	a5 91       	lpm	r26, Z+
     170:	b4 91       	lpm	r27, Z
     172:	8f b7       	in	r24, 0x3f	; 63
     174:	f8 94       	cli
     176:	ec 91       	ld	r30, X
     178:	61 11       	cpse	r22, r1
     17a:	26 c0       	rjmp	.+76     	;  0x1c8
     17c:	30 95       	com	r19
     17e:	3e 23       	and	r19, r30
     180:	3c 93       	st	X, r19
     182:	8f bf       	out	0x3f, r24	; 63
     184:	08 95       	ret
     186:	27 30       	cpi	r18, 0x07	; 7
     188:	a9 f0       	breq	.+42     	;  0x1b4
     18a:	28 30       	cpi	r18, 0x08	; 8
     18c:	c9 f0       	breq	.+50     	;  0x1c0
     18e:	24 30       	cpi	r18, 0x04	; 4
     190:	49 f7       	brne	.-46     	;  0x164
     192:	80 91 80 00 	lds	r24, 0x0080	;  0x800080
     196:	8f 7d       	andi	r24, 0xDF	; 223
     198:	03 c0       	rjmp	.+6      	;  0x1a0
     19a:	80 91 80 00 	lds	r24, 0x0080	;  0x800080
     19e:	8f 77       	andi	r24, 0x7F	; 127
     1a0:	80 93 80 00 	sts	0x0080, r24	;  0x800080
     1a4:	df cf       	rjmp	.-66     	;  0x164
     1a6:	84 b5       	in	r24, 0x24	; 36
     1a8:	8f 77       	andi	r24, 0x7F	; 127
     1aa:	84 bd       	out	0x24, r24	; 36
     1ac:	db cf       	rjmp	.-74     	;  0x164
     1ae:	84 b5       	in	r24, 0x24	; 36
     1b0:	8f 7d       	andi	r24, 0xDF	; 223
     1b2:	fb cf       	rjmp	.-10     	;  0x1aa
     1b4:	80 91 b0 00 	lds	r24, 0x00B0	;  0x8000b0
     1b8:	8f 77       	andi	r24, 0x7F	; 127
     1ba:	80 93 b0 00 	sts	0x00B0, r24	;  0x8000b0
     1be:	d2 cf       	rjmp	.-92     	;  0x164
     1c0:	80 91 b0 00 	lds	r24, 0x00B0	;  0x8000b0
     1c4:	8f 7d       	andi	r24, 0xDF	; 223
     1c6:	f9 cf       	rjmp	.-14     	;  0x1ba
     1c8:	3e 2b       	or	r19, r30
     1ca:	da cf       	rjmp	.-76     	;  0x180
     1cc:	3f b7       	in	r19, 0x3f	; 63
     1ce:	f8 94       	cli
     1d0:	80 91 15 01 	lds	r24, 0x0115	;  0x800115
     1d4:	90 91 16 01 	lds	r25, 0x0116	;  0x800116
     1d8:	a0 91 17 01 	lds	r26, 0x0117	;  0x800117
     1dc:	b0 91 18 01 	lds	r27, 0x0118	;  0x800118
     1e0:	26 b5       	in	r18, 0x26	; 38
     1e2:	a8 9b       	sbis	0x15, 0	; 21
     1e4:	05 c0       	rjmp	.+10     	;  0x1f0
     1e6:	2f 3f       	cpi	r18, 0xFF	; 255
     1e8:	19 f0       	breq	.+6      	;  0x1f0
     1ea:	01 96       	adiw	r24, 0x01	; 1
     1ec:	a1 1d       	adc	r26, r1
     1ee:	b1 1d       	adc	r27, r1
     1f0:	3f bf       	out	0x3f, r19	; 63
     1f2:	ba 2f       	mov	r27, r26
     1f4:	a9 2f       	mov	r26, r25
     1f6:	98 2f       	mov	r25, r24
     1f8:	88 27       	eor	r24, r24
     1fa:	bc 01       	movw	r22, r24
     1fc:	cd 01       	movw	r24, r26
     1fe:	62 0f       	add	r22, r18
     200:	71 1d       	adc	r23, r1
     202:	81 1d       	adc	r24, r1
     204:	91 1d       	adc	r25, r1
     206:	42 e0       	ldi	r20, 0x02	; 2
     208:	66 0f       	add	r22, r22
     20a:	77 1f       	adc	r23, r23
     20c:	88 1f       	adc	r24, r24
     20e:	99 1f       	adc	r25, r25
     210:	4a 95       	dec	r20
     212:	d1 f7       	brne	.-12     	;  0x208
     214:	08 95       	ret
     216:	1f 92       	push	r1
     218:	0f 92       	push	r0
     21a:	0f b6       	in	r0, 0x3f	; 63
     21c:	0f 92       	push	r0
     21e:	11 24       	eor	r1, r1
     220:	2f 93       	push	r18
     222:	3f 93       	push	r19
     224:	8f 93       	push	r24
     226:	9f 93       	push	r25
     228:	af 93       	push	r26
     22a:	bf 93       	push	r27
     22c:	80 91 11 01 	lds	r24, 0x0111	;  0x800111
     230:	90 91 12 01 	lds	r25, 0x0112	;  0x800112
     234:	a0 91 13 01 	lds	r26, 0x0113	;  0x800113
     238:	b0 91 14 01 	lds	r27, 0x0114	;  0x800114
     23c:	30 91 10 01 	lds	r19, 0x0110	;  0x800110
     240:	23 e0       	ldi	r18, 0x03	; 3
     242:	23 0f       	add	r18, r19
     244:	2d 37       	cpi	r18, 0x7D	; 125
     246:	58 f5       	brcc	.+86     	;  0x29e
     248:	01 96       	adiw	r24, 0x01	; 1
     24a:	a1 1d       	adc	r26, r1
     24c:	b1 1d       	adc	r27, r1
     24e:	20 93 10 01 	sts	0x0110, r18	;  0x800110
     252:	80 93 11 01 	sts	0x0111, r24	;  0x800111
     256:	90 93 12 01 	sts	0x0112, r25	;  0x800112
     25a:	a0 93 13 01 	sts	0x0113, r26	;  0x800113
     25e:	b0 93 14 01 	sts	0x0114, r27	;  0x800114
     262:	80 91 15 01 	lds	r24, 0x0115	;  0x800115
     266:	90 91 16 01 	lds	r25, 0x0116	;  0x800116
     26a:	a0 91 17 01 	lds	r26, 0x0117	;  0x800117
     26e:	b0 91 18 01 	lds	r27, 0x0118	;  0x800118
     272:	01 96       	adiw	r24, 0x01	; 1
     274:	a1 1d       	adc	r26, r1
     276:	b1 1d       	adc	r27, r1
     278:	80 93 15 01 	sts	0x0115, r24	;  0x800115
     27c:	90 93 16 01 	sts	0x0116, r25	;  0x800116
     280:	a0 93 17 01 	sts	0x0117, r26	;  0x800117
     284:	b0 93 18 01 	sts	0x0118, r27	;  0x800118
     288:	bf 91       	pop	r27
     28a:	af 91       	pop	r26
     28c:	9f 91       	pop	r25
     28e:	8f 91       	pop	r24
     290:	3f 91       	pop	r19
     292:	2f 91       	pop	r18
     294:	0f 90       	pop	r0
     296:	0f be       	out	0x3f, r0	; 63
     298:	0f 90       	pop	r0
     29a:	1f 90       	pop	r1
     29c:	18 95       	reti
     29e:	26 e8       	ldi	r18, 0x86	; 134
     2a0:	23 0f       	add	r18, r19
     2a2:	02 96       	adiw	r24, 0x02	; 2
     2a4:	a1 1d       	adc	r26, r1
     2a6:	b1 1d       	adc	r27, r1
     2a8:	d2 cf       	rjmp	.-92     	;  0x24e
     2aa:	78 94       	sei
     2ac:	84 b5       	in	r24, 0x24	; 36
     2ae:	82 60       	ori	r24, 0x02	; 2
     2b0:	84 bd       	out	0x24, r24	; 36
     2b2:	84 b5       	in	r24, 0x24	; 36
     2b4:	81 60       	ori	r24, 0x01	; 1
     2b6:	84 bd       	out	0x24, r24	; 36
     2b8:	85 b5       	in	r24, 0x25	; 37
     2ba:	82 60       	ori	r24, 0x02	; 2
     2bc:	85 bd       	out	0x25, r24	; 37
     2be:	85 b5       	in	r24, 0x25	; 37
     2c0:	81 60       	ori	r24, 0x01	; 1
     2c2:	85 bd       	out	0x25, r24	; 37
     2c4:	80 91 6e 00 	lds	r24, 0x006E	;  0x80006e
     2c8:	81 60       	ori	r24, 0x01	; 1
     2ca:	80 93 6e 00 	sts	0x006E, r24	;  0x80006e
     2ce:	10 92 81 00 	sts	0x0081, r1	;  0x800081
     2d2:	80 91 81 00 	lds	r24, 0x0081	;  0x800081
     2d6:	82 60       	ori	r24, 0x02	; 2
     2d8:	80 93 81 00 	sts	0x0081, r24	;  0x800081
     2dc:	80 91 81 00 	lds	r24, 0x0081	;  0x800081
     2e0:	81 60       	ori	r24, 0x01	; 1
     2e2:	80 93 81 00 	sts	0x0081, r24	;  0x800081
     2e6:	80 91 80 00 	lds	r24, 0x0080	;  0x800080
     2ea:	81 60       	ori	r24, 0x01	; 1
     2ec:	80 93 80 00 	sts	0x0080, r24	;  0x800080
     2f0:	80 91 b1 00 	lds	r24, 0x00B1	;  0x8000b1
     2f4:	84 60       	ori	r24, 0x04	; 4
     2f6:	80 93 b1 00 	sts	0x00B1, r24	;  0x8000b1
     2fa:	80 91 b0 00 	lds	r24, 0x00B0	;  0x8000b0
     2fe:	81 60       	ori	r24, 0x01	; 1
     300:	80 93 b0 00 	sts	0x00B0, r24	;  0x8000b0
     304:	80 91 7a 00 	lds	r24, 0x007A	;  0x80007a
     308:	84 60       	ori	r24, 0x04	; 4
     30a:	80 93 7a 00 	sts	0x007A, r24	;  0x80007a
     30e:	80 91 7a 00 	lds	r24, 0x007A	;  0x80007a
     312:	82 60       	ori	r24, 0x02	; 2
     314:	80 93 7a 00 	sts	0x007A, r24	;  0x80007a
     318:	80 91 7a 00 	lds	r24, 0x007A	;  0x80007a
     31c:	81 60       	ori	r24, 0x01	; 1
     31e:	80 93 7a 00 	sts	0x007A, r24	;  0x80007a
     322:	80 91 7a 00 	lds	r24, 0x007A	;  0x80007a
     326:	80 68       	ori	r24, 0x80	; 128
     328:	80 93 7a 00 	sts	0x007A, r24	;  0x80007a
     32c:	10 92 c1 00 	sts	0x00C1, r1	;  0x8000c1
     330:	30 e0       	ldi	r19, 0x00	; 0
     332:	e3 2e       	mov	r14, r19
     334:	31 e0       	ldi	r19, 0x01	; 1
     336:	f3 2e       	mov	r15, r19
     338:	c8 e0       	ldi	r28, 0x08	; 8
     33a:	d1 e0       	ldi	r29, 0x01	; 1
     33c:	09 91       	ld	r16, Y+
     33e:	80 2f       	mov	r24, r16
     340:	0e 94 7b 00 	call	0xf6	;  0xf6
     344:	f7 01       	movw	r30, r14
     346:	11 91       	ld	r17, Z+
     348:	7f 01       	movw	r14, r30
     34a:	81 2f       	mov	r24, r17
     34c:	0e 94 7b 00 	call	0xf6	;  0xf6
     350:	60 e0       	ldi	r22, 0x00	; 0
     352:	80 2f       	mov	r24, r16
     354:	0e 94 9a 00 	call	0x134	;  0x134
     358:	61 e0       	ldi	r22, 0x01	; 1
     35a:	81 2f       	mov	r24, r17
     35c:	0e 94 9a 00 	call	0x134	;  0x134
     360:	f1 e0       	ldi	r31, 0x01	; 1
     362:	c0 31       	cpi	r28, 0x10	; 16
     364:	df 07       	cpc	r29, r31
     366:	51 f7       	brne	.-44     	;  0x33c
     368:	20 e0       	ldi	r18, 0x00	; 0
     36a:	c2 2e       	mov	r12, r18
     36c:	20 e0       	ldi	r18, 0x00	; 0
     36e:	d2 2e       	mov	r13, r18
     370:	08 e0       	ldi	r16, 0x08	; 8
     372:	11 e0       	ldi	r17, 0x01	; 1
     374:	f8 01       	movw	r30, r16
     376:	31 90       	ld	r3, Z+
     378:	8f 01       	movw	r16, r30
     37a:	61 e0       	ldi	r22, 0x01	; 1
     37c:	83 2d       	mov	r24, r3
     37e:	0e 94 9a 00 	call	0x134	;  0x134
     382:	90 e0       	ldi	r25, 0x00	; 0
     384:	e9 2e       	mov	r14, r25
     386:	91 e0       	ldi	r25, 0x01	; 1
     388:	f9 2e       	mov	r15, r25
     38a:	f7 01       	movw	r30, r14
     38c:	21 90       	ld	r2, Z+
     38e:	7f 01       	movw	r14, r30
     390:	60 e0       	ldi	r22, 0x00	; 0
     392:	82 2d       	mov	r24, r2
     394:	0e 94 9a 00 	call	0x134	;  0x134
     398:	0e 94 e6 00 	call	0x1cc	;  0x1cc
     39c:	2b 01       	movw	r4, r22
     39e:	3c 01       	movw	r6, r24
     3a0:	88 ec       	ldi	r24, 0xC8	; 200
     3a2:	88 2e       	mov	r8, r24
     3a4:	91 2c       	mov	r9, r1
     3a6:	a1 2c       	mov	r10, r1
     3a8:	b1 2c       	mov	r11, r1
     3aa:	0e 94 e6 00 	call	0x1cc	;  0x1cc
     3ae:	64 19       	sub	r22, r4
     3b0:	75 09       	sbc	r23, r5
     3b2:	86 09       	sbc	r24, r6
     3b4:	97 09       	sbc	r25, r7
     3b6:	68 3e       	cpi	r22, 0xE8	; 232
     3b8:	73 40       	sbci	r23, 0x03	; 3
     3ba:	81 05       	cpc	r24, r1
     3bc:	91 05       	cpc	r25, r1
     3be:	a8 f3       	brcs	.-22     	;  0x3aa
     3c0:	f1 e0       	ldi	r31, 0x01	; 1
     3c2:	8f 1a       	sub	r8, r31
     3c4:	91 08       	sbc	r9, r1
     3c6:	a1 08       	sbc	r10, r1
     3c8:	b1 08       	sbc	r11, r1
     3ca:	28 ee       	ldi	r18, 0xE8	; 232
     3cc:	42 0e       	add	r4, r18
     3ce:	23 e0       	ldi	r18, 0x03	; 3
     3d0:	52 1e       	adc	r5, r18
     3d2:	61 1c       	adc	r6, r1
     3d4:	71 1c       	adc	r7, r1
     3d6:	81 14       	cp	r8, r1
     3d8:	91 04       	cpc	r9, r1
     3da:	a1 04       	cpc	r10, r1
     3dc:	b1 04       	cpc	r11, r1
     3de:	29 f7       	brne	.-54     	;  0x3aa
     3e0:	61 e0       	ldi	r22, 0x01	; 1
     3e2:	82 2d       	mov	r24, r2
     3e4:	0e 94 9a 00 	call	0x134	;  0x134
     3e8:	f8 e0       	ldi	r31, 0x08	; 8
     3ea:	ef 16       	cp	r14, r31
     3ec:	f1 e0       	ldi	r31, 0x01	; 1
     3ee:	ff 06       	cpc	r15, r31
     3f0:	61 f6       	brne	.-104    	;  0x38a
     3f2:	60 e0       	ldi	r22, 0x00	; 0
     3f4:	83 2d       	mov	r24, r3
     3f6:	0e 94 9a 00 	call	0x134	;  0x134
     3fa:	c0 17       	cp	r28, r16
     3fc:	d1 07       	cpc	r29, r17
     3fe:	09 f0       	breq	.+2      	;  0x402
     400:	b9 cf       	rjmp	.-142    	;  0x374
     402:	c1 14       	cp	r12, r1
     404:	d1 04       	cpc	r13, r1
     406:	09 f4       	brne	.+2      	;  0x40a
     408:	b3 cf       	rjmp	.-154    	;  0x370
     40a:	0e 94 00 00 	call	0	;  0x0
     40e:	b0 cf       	rjmp	.-160    	;  0x370
     410:	f8 94       	cli
     412:	ff cf       	rjmp	.-2      	;  0x412
     414:	0d 0c       	add	r0, r13
     416:	0b 0a       	sbc	r0, r27
     418:	09 08       	sbc	r0, r9
     41a:	07 06       	cpc	r0, r23
     41c:	11 10       	cpse	r1, r1
     41e:	0f 0e       	add	r0, r31
     420:	05 04       	cpc	r0, r5
     422:	03 02       	muls	r16, r19
