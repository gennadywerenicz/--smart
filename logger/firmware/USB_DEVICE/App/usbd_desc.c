#include "usbd_desc.h"
#include "usbd_ctlreq.h"
#include "usbd_cdc.h"
#include <string.h>
/* VID/PID от ST для CDC: для своего изделия получить собственные. */
#define USBD_VID 0x0483
#define USBD_PID 0x5740
#define USBD_LANGID 0x0409
static uint8_t desc_dev[18]={
 18,USB_DESC_TYPE_DEVICE,0x00,0x02,0x02,0x02,0x01,64,
 LOBYTE(USBD_VID),HIBYTE(USBD_VID),LOBYTE(USBD_PID),HIBYTE(USBD_PID),
 0x00,0x02,USBD_IDX_MFC_STR,USBD_IDX_PRODUCT_STR,USBD_IDX_SERIAL_STR,1};
static uint8_t desc_lang[4]={4,USB_DESC_TYPE_STRING,LOBYTE(USBD_LANGID),
 HIBYTE(USBD_LANGID)};
static uint8_t desc_mfc[32],desc_prod[64],desc_ser[32],desc_cfg[32];
static uint8_t* get_dev(USBD_SpeedTypeDef sp,uint16_t *len){
    (void)sp; *len=sizeof(desc_dev); return desc_dev; }
static uint8_t* get_lang(USBD_SpeedTypeDef sp,uint16_t *len){
    (void)sp; *len=sizeof(desc_lang); return desc_lang; }
static uint8_t* str_desc(const char *s,uint8_t *buf,uint16_t *len){
    uint8_t n=(uint8_t)strlen(s); buf[0]=(uint8_t)(n*2+2);
    buf[1]=USB_DESC_TYPE_STRING;
    for(uint8_t i=0;i<n;i++){ buf[2+2*i]=(uint8_t)s[i]; buf[3+2*i]=0; }
    *len=buf[0]; return buf;
}
static uint8_t* get_mfc(USBD_SpeedTypeDef sp,uint16_t *len){
    (void)sp; return str_desc("Gennady Werenicz",desc_mfc,len); }
static uint8_t* get_prod(USBD_SpeedTypeDef sp,uint16_t *len){
    (void)sp; return str_desc("LOGGER EV Universal",desc_prod,len); }
static uint8_t* get_ser(USBD_SpeedTypeDef sp,uint16_t *len){
    (void)sp;
    /* Серийник из уникального ID чипа */
    uint32_t id=HAL_GetUIDw0()^HAL_GetUIDw1()^HAL_GetUIDw2();
    char tmp[12]; const char *hx="0123456789ABCDEF";
    for(int i=0;i<8;i++) tmp[i]=hx[(id>>((7-i)*4))&0xF];
    tmp[8]=0; return str_desc(tmp,desc_ser,len);
}
static uint8_t* get_cfg(USBD_SpeedTypeDef sp,uint16_t *len){
    (void)sp; return str_desc("CDC Config",desc_cfg,len); }
USBD_DescriptorsTypeDef FS_Desc={
 get_dev,get_lang,get_mfc,get_prod,get_ser,get_cfg,get_cfg};
