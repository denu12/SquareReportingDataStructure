#pragma once
// Startup audit only: bind the original open file, consume one real record,
// and stop after the selected native constructor/insert has consumed it.
// This mode never certifies full construction, queries, correctness, or ISA coverage.
#include <array>
#include <chrono>
#include <cstdlib>
#include <cstdint>
#include <cstring>
#include <fcntl.h>
#include <iomanip>
#include <iostream>
#include <sstream>
#include <stdexcept>
#include <string>
#include <sys/stat.h>
#include <unistd.h>
#include <vector>
namespace drr_audit {
inline bool enabled(){return std::getenv("DRR_STARTUP_CONTEXT")!=nullptr;}
inline int input_fd=-1;
inline std::string algorithm,path,record_hex;inline unsigned dimension;
inline std::uint64_t declared_n,declared_q;inline struct stat identity{};
inline std::vector<std::uint32_t> first_point,query_low,query_high;
inline bool is_square=false;inline std::uint64_t radius_lo=0,radius_hi=0;
inline unsigned long long expected(const char* key){const char* v=std::getenv(key);if(!v)throw std::runtime_error("Missing startup certificate field");return std::stoull(v);}
inline void validate(const struct stat& st){
 if(std::uint64_t(st.st_dev)!=expected("DRR_STARTUP_DEV") || std::uint64_t(st.st_ino)!=expected("DRR_STARTUP_INO") || std::uint64_t(st.st_size)!=expected("DRR_STARTUP_SIZE") || std::uint64_t(st.st_mtim.tv_sec)*1000000000+st.st_mtim.tv_nsec!=expected("DRR_STARTUP_MTIME_NS"))throw std::runtime_error("Startup input certificate identity changed");
}
inline void bind(const std::string& filename,const std::string& name){
 if(!enabled())return;
 path=filename;algorithm=name;int fd=::open(path.c_str(),O_RDONLY|O_CLOEXEC);
 if(fd<0)throw std::runtime_error("Cannot open startup original input");
 try{
  if(::fstat(fd,&identity))throw std::runtime_error("Cannot stat startup input");validate(identity);
  auto read=[&](void* p,std::size_t n){if(::read(fd,p,n)!=ssize_t(n))throw std::runtime_error("Truncated startup original input");};
  std::array<char,8> magic{};read(magic.data(),8);
  if(std::memcmp(magic.data(),"ESA2D01\0",8)==0){dimension=2;}
  else if(std::memcmp(magic.data(),"SQUARE1\0",8)==0){is_square=true;read(&dimension,4);}
  else{::lseek(fd,0,SEEK_SET);read(&dimension,4);}
  read(&declared_n,8);read(&declared_q,8);
  if(!declared_n || dimension<2 || dimension>1024)throw std::runtime_error("Startup requires a nonempty supported original input");
  first_point.resize(dimension);read(first_point.data(),4*dimension);
  std::ostringstream hex;hex<<std::hex<<std::setfill('0');for(auto x:first_point)for(unsigned j=0;j<4;++j)hex<<std::setw(2)<<((x>>(8*j))&255);record_hex=hex.str();
  if(declared_q){const auto offset=::lseek(fd,0,SEEK_CUR)-4*dimension+declared_n*4*dimension;::lseek(fd,offset,SEEK_SET);query_low.resize(dimension);read(query_low.data(),4*dimension);if(is_square){query_high.resize(dimension);read(query_high.data(),4*dimension);}else{read(&radius_lo,8);read(&radius_hi,8);}}
  input_fd=fd;
 }catch(...){::close(fd);throw;}
}
template<class Clock> inline typename Clock::time_point now(){return enabled()?typename Clock::time_point{}:Clock::now();}
inline void checkpoint(const char* operation){
 if(!enabled())return;
 struct stat st{};if(input_fd<0 || ::fstat(input_fd,&st))throw std::runtime_error("Startup original input disappeared");validate(st);struct stat named{};if(::stat(path.c_str(),&named))throw std::runtime_error("Startup path disappeared");validate(named);
 std::cout<<"{\"status\":\"startup_complete\",\"scope\":\"partial_first_real_record\",\"phase\":\"first_actual_operation\",\"algorithm\":\""<<algorithm<<"\",\"dimension\":"<<dimension<<",\"declared_n\":"<<declared_n<<",\"declared_queries\":"<<declared_q<<",\"consumed_records\":1,\"first_record_hex\":\""<<record_hex<<"\",\"operation\":\""<<operation<<"\",\"input_stat\":{\"dev\":"<<std::uint64_t(st.st_dev)<<",\"ino\":"<<std::uint64_t(st.st_ino)<<",\"size\":"<<std::uint64_t(st.st_size)<<",\"mtime_ns\":"<<std::uint64_t(st.st_mtim.tv_sec)*1000000000+st.st_mtim.tv_nsec<<"},\"context\":"<<std::getenv("DRR_STARTUP_CONTEXT")<<"}\n"<<std::flush;
 std::exit(0);
}
}
